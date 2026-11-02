"""Groupe G8 des tuteurs (docs/PLAN-TUTEUR.md §4 et §7) : la réflexion, le pilotage et le regard sur soi.

Un tuteur rend, à un pas de la réflexion, une liste fermée d'options avec un score (`tuteurs.Option`) ; le réseau choisira dans la liste.
Ce fichier porte les quinze tuteurs du groupe, chacun avec ses exemples tenus à part et sa mesure sans réseau :

- r1  le plan d'une tâche selon sa famille         (`tuteur_plan`, `tuteur_plan_entier`)
- r6  le test à lancer d'abord                      (`tuteur_test_d_abord`)
- r7  le budget                                     (`tuteur_budget`)
- r8  explorer ou agir                              (`tuteur_explorer_ou_agir`)
- r9  la question à l'humain                        (`tuteur_question`)
- r10 ce qu'il faut noter                           (`tuteur_a_noter`)
- r11 le choix entre K essais                       (`tuteur_choix_essai`)
- r12 la décomposition en sous-tâches               (`tuteur_sous_taches`)
- r13 la vérification avant de rendre               (`tuteur_verification`)
- r21 le carnet d'hypothèses                        (`tuteur_carnet`)
- r22 la prédiction avant l'action                  (`tuteur_prediction`)
- r23 les invariants                                (`tuteur_invariants`)
- r24 la leçon tirée d'une réussite                 (`Catalogue`, `tuteur_lecon`)
- r25 la confiance par sorte de décision            (`tuteur_confiance`)
- r26 le relecteur                                  (`tuteur_relecteur`)

Les sources : les trajectoires du solveur (jeu `data/jeux/reflexion-v3/`, 4 327 tâches : paramètre, renommage, remplacement, nom mort,
faute, ordre, commit, réparation), les trajectoires du pilote en boucle fermée (`data/mesures/pilote.*.trajectoires.pkl` : F3, P5, F2),
les K essais des commits (`pilote.kessais-*`), la borne du réessai (`pilote.kessais-borne.json`), CommitPackFT et son partage par dépôt.

Exemple : `python -m tuteurs.g8_reflexion_pilotage extraire` (une fois : les trajectoires résumées dans `data/tuteurs/g8_reflexion_pilotage/`),
puis `python -m tuteurs.g8_reflexion_pilotage mesurer r1 r7` (les mesures dans `data/mesures/tuteurs/réflexion-<n>.json`).
"""

from __future__ import annotations

import ast
import collections
import gzip
import json
import math
import pickle
import re
import statistics
import sys
from pathlib import Path
from typing import Iterable

from tuteurs import RACINE_POC, Exemple, Option, couverture, ecrire_mesure

DONNEES = RACINE_POC / "data"
MESURES = DONNEES / "mesures"
JEU_REFLEXION = DONNEES / "jeux" / "reflexion-v3"
CACHE = DONNEES / "tuteurs" / "g8_reflexion_pilotage"

# Les boucles fermées du pilote dans l'environnement de réflexion (nom court → fichier) : F3 (pilote à graphe avec erreurs et notes),
# P5 (démonstrations à essais ratés, poids des familles), F2 (pilote à graphe corrigé, les 367 tâches fabriquées seulement).
BOUCLES = {
    "F3-g04m": "pilote.v3graphe-g04m.boucle.dev-test.trajectoires.pkl",
    "F3-g2m": "pilote.v3graphe-g2m.boucle.dev-test.trajectoires.pkl",
    "F3-g2m-sansfaits": "pilote.v3graphe-g2m-sansfaits.boucle.dev-test.trajectoires.pkl",
    "P5-g04m": "pilote.essais-g04m.essais.dev-test.trajectoires.pkl",
    "P5-g2m": "pilote.essais-g2m.essais.dev-test.trajectoires.pkl",
    "P5-g04m-aucun": "pilote.essais-g04m-aucun.essais.dev-test.trajectoires.pkl",
    "F2-c3-g04m": "pilote.v2graphe-c3-g04m.boucle.dev-test.trajectoires.pkl",
    "F2-c3-g2m": "pilote.v2graphe-c3-g2m.boucle.dev-test.trajectoires.pkl",
}
BORNE_DE_PAS = 1500


# ═══════════════════════════════ les trajectoires résumées ═══════════════════════════════

def sorte_normalisee(sorte: str | None, action: str) -> str:
    """La sorte d'un pas, la même pour le solveur et le pilote.

    À quoi ça sert : le solveur écrit `op`, le pilote `op:copier` ; `rendre` cache « fait » ou « échec » ; `noter` cache sa sorte.
    Exemple : sorte_normalisee("op", "<op> copier $1 #210975 texte=1 </op>") → "op:copier" ; ("rendre", "rendre fait") → "rendre fait" ;
    ("noter", "noter valeur_retenue #2 texte=1") → "noter:valeur_retenue".
    Ce qu'elle fait : lit le verbe dans l'action quand la sorte ne le porte pas.
    """
    sorte = sorte or ""
    if sorte == "op" or sorte.startswith("op:") or action.startswith("<op>"):
        mots = action.split()
        return "op:" + (mots[1] if len(mots) > 1 and mots[0] == "<op>" else sorte.removeprefix("op:"))
    if sorte == "rendre" or action.startswith("rendre"):
        return "rendre " + (action.split()[1] if len(action.split()) > 1 else "?")
    if sorte == "noter" or action.startswith("noter"):
        return "noter:" + (action.split()[1] if len(action.split()) > 1 else "?")
    return sorte or action.split()[0]


def _resume_de_pas(sorte: str | None, action: str, retour: str, profondeur: int) -> list:
    return [sorte_normalisee(sorte, action), action[:200], (retour or "")[:140], profondeur]


def extraire() -> dict:
    """Les trajectoires résumées, une fois, dans `data/tuteurs/g8_reflexion_pilotage/trajectoires.jsonl.gz`.

    À quoi ça sert : les fichiers `.trajectoires.pkl` pèsent 30 à 960 Mo (fenêtres, coûts) ; les tuteurs n'ont besoin que de la suite des
    actions, de leurs retours et de l'issue. Une ligne par (source, tâche) : {source, id, famille, split, réussie, verdict, pas, borne,
    exception, essais, mutation, pas_résumés : [[sorte, action, retour, profondeur], …]}.
    Exemple : la tâche `réparation:…voisinage.py:…parente:216:constante:15571` du solveur → 13 pas, de « lancer_tests » à « rendre fait ».
    Ce qu'elle fait : lit le jeu du solveur (train, dev, test) puis chaque boucle, un fichier à la fois (mémoire bornée).
    """
    CACHE.mkdir(parents=True, exist_ok=True)
    sortie = CACHE / "trajectoires.jsonl.gz"
    compte: collections.Counter = collections.Counter()
    with gzip.open(sortie, "wt", encoding="utf-8") as f:
        for split in ("train", "dev", "test"):
            for ligne in gzip.open(JEU_REFLEXION / f"{split}.jsonl.gz", "rt", encoding="utf-8"):
                r = json.loads(ligne)
                pas = [_resume_de_pas(p.get("sorte"), p["action"], p.get("retour", ""), p.get("profondeur", 0)) for p in r["pas"]]
                f.write(json.dumps({"source": "solveur", "id": r["id"], "famille": r["famille"], "split": r["split"],
                                    "réussie": r["verdict"] == "fait", "verdict": r["verdict"], "pas": len(pas), "borne": False,
                                    "exception": r.get("exception"), "mutation": r.get("mutation"), "trace": r.get("trace"),
                                    "ligne fautive dans la trace": r.get("ligne fautive dans la trace"), "contrôle": r.get("contrôle"),
                                    "cibles_pytest": r.get("cibles_pytest"), "but": r.get("but"), "fichier": r.get("fichier"),
                                    "fonction": r.get("fonction"), "N": r.get("N"), "pas_résumés": pas}, ensure_ascii=False) + "\n")
                compte["solveur"] += 1
        for nom, fichier in BOUCLES.items():
            chemin = MESURES / fichier
            if not chemin.exists():
                continue
            with open(chemin, "rb") as g:
                bilans = pickle.load(g)
            for r in bilans:
                pas = [_resume_de_pas(p.get("sorte"), p["action"], p.get("retour", ""), p.get("profondeur", 0)) for p in r.get("trajectoire", [])]
                f.write(json.dumps({"source": nom, "id": r.get("id"), "famille": r.get("famille"), "split": r.get("split"),
                                    "réussie": bool(r.get("réussie")), "verdict": r.get("verdict rendu"), "pas": r.get("pas", len(pas)),
                                    "borne": r.get("pas", 0) >= BORNE_DE_PAS, "exception": r.get("exception"),
                                    "essais": r.get("essais"), "pas_résumés": pas}, ensure_ascii=False) + "\n")
                compte[nom] += 1
            del bilans
    (CACHE / "trajectoires.resume.json").write_text(json.dumps(compte, ensure_ascii=False, indent=1))
    return dict(compte)


def trajectoires(sources: Iterable[str] | None = None, familles: Iterable[str] | None = None) -> list[dict]:
    """Les trajectoires résumées (voir `extraire`), filtrées par source et par famille."""
    sources = set(sources) if sources else None
    familles = set(familles) if familles else None
    sortie = []
    for ligne in gzip.open(CACHE / "trajectoires.jsonl.gz", "rt", encoding="utf-8"):
        r = json.loads(ligne)
        if (sources is None or r["source"] in sources) and (familles is None or r["famille"] in familles):
            sortie.append(r)
    return sortie


def _rangees(scores: dict, source: str) -> list[Option]:
    """Un dictionnaire valeur → score en liste d'options rangée (score décroissant, puis la valeur pour départager de façon stable)."""
    return [Option(v, float(s), source) for v, s in sorted(scores.items(), key=lambda x: (-x[1], str(x[0])))]


def _ecrire(numero: int, nom: str, mesures: dict, details: dict) -> Path:
    """Écrit la mesure principale (la première variante de `mesures`) et toutes les variantes dans les détails."""
    principale = next(iter(mesures.values()))
    return ecrire_mesure("réflexion", numero, nom, principale, {**details, "variantes": mesures})


# ═══════════════════════════════ r1 — le plan d'une tâche selon sa famille ═══════════════════════════════
#
# Le plan est la suite des sortes d'action d'une trajectoire réussie. Deux tuteurs :
# - pas à pas : la sorte suivante, sachant la famille et les sortes précédentes (comptes avec repli : trois, deux, une, aucune précédente) ;
# - entier : la liste des plans entiers de la famille, chacun compressé (une suite de sortes identiques comptée une fois), rangés par compte.

PLAN_TETE = "∅"


def compresser(sortes: list[str]) -> tuple[str, ...]:
    """Le plan compressé : les répétitions consécutives d'une même sorte comptées une fois.

    Exemple : [lancer_tests, lire, lire, lire, noter:valeur_retenue, op:copier, op:remplacer, lancer_tests, essayer, rendre fait]
    → (lancer_tests, lire, noter:valeur_retenue, op:copier, op:remplacer, lancer_tests, essayer, rendre fait).
    """
    sortie: list[str] = []
    for s in sortes:
        if not sortie or sortie[-1] != s:
            sortie.append(s)
    return tuple(sortie)


class ComptesDePlan:
    """Les comptes de sortes suivantes par famille et par contexte (les n sortes précédentes, n = 0 à 3), tirés des trajectoires réussies.

    À quoi ça sert : la bibliothèque de plans du tuteur r1, et la base des tuteurs r7 (écart au plan) et r8.
    Exemple : après (réparation, [lancer_tests, lire]) → noter:hypothèse 1 715, lire 3 ; après (paramètre, [lire]) → noter:valeur_retenue …
    """

    def __init__(self, trajs: list[dict], ordre: int = 3, compresse: bool = False):
        self.ordre = ordre
        self.compresse = compresse
        self.comptes: dict[tuple, collections.Counter] = collections.defaultdict(collections.Counter)
        self.plans: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
        for r in trajs:
            sortes = [p[0] for p in r["pas_résumés"]]
            if compresse:
                sortes = list(compresser(sortes))
            self.plans[r["famille"]][compresser([p[0] for p in r["pas_résumés"]])] += 1
            histoire = [PLAN_TETE] * ordre
            for s in sortes:
                for n in range(ordre + 1):
                    self.comptes[(r["famille"], tuple(histoire[len(histoire) - n:]) if n else ())][s] += 1
                    self.comptes[("*", tuple(histoire[len(histoire) - n:]) if n else ())][s] += 1
                histoire.append(s)

    def suivantes(self, famille: str, precedentes: list[str], repli: bool = True, ordre: int | None = None) -> dict[str, float]:
        """Les sortes suivantes et leur probabilité : le contexte le plus long qui a des comptes, puis les plus courts pour compléter la
        liste (repli de type Katz : chaque niveau garde la masse que le niveau plus long lui laisse)."""
        ordre = self.ordre if ordre is None else ordre
        histoire = ([PLAN_TETE] * ordre + list(precedentes))[-ordre:] if ordre else []
        scores: dict[str, float] = {}
        masse = 1.0
        for n in range(ordre, -1, -1):
            c = self.comptes.get((famille, tuple(histoire[len(histoire) - n:]) if n else ()))
            if not c:
                continue
            total = sum(c.values())
            neuves = {s: v for s, v in c.items() if s not in scores}
            if not neuves:
                continue
            part = masse * (0.9 if n else 1.0)
            for s, v in neuves.items():
                scores[s] = part * v / total
            masse -= part * sum(neuves.values()) / total
            if not repli or masse <= 1e-9:
                break
        return scores


def tuteur_plan(contexte: dict, comptes: ComptesDePlan, ordre: int | None = None) -> list[Option]:
    """r1, pas à pas : la sorte d'action suivante d'une tâche, sachant sa famille et ce qui a déjà été fait.

    Exemple : contexte = {"famille": "réparation", "précédentes": ["lancer_tests", "lire"]} → [noter:hypothèse 0.99, lire …].
    Ce qu'elle fait : lit les comptes de `ComptesDePlan` (repli sur les contextes plus courts).
    """
    sortes = contexte["précédentes"]
    if comptes.compresse:
        sortes = list(compresser(sortes))
    return _rangees(comptes.suivantes(contexte["famille"], sortes, ordre=ordre), "historique")


def tuteur_plan_entier(contexte: dict, comptes: ComptesDePlan) -> list[Option]:
    """r1, entier : les plans compressés de la famille, rangés par le nombre de trajectoires réussies qui les ont suivis.

    Exemple : {"famille": "réparation"} → [(lancer_tests, lire, noter:hypothèse, lire, noter:valeur_retenue, op:copier, op:remplacer,
    lancer_tests, essayer, rendre fait) 0.83, …].
    """
    c = comptes.plans.get(contexte["famille"], collections.Counter())
    total = sum(c.values()) or 1
    return _rangees({p: v / total for p, v in c.items()}, "historique")


def mesurer_r1() -> dict:
    """r1 : comptes sur les trajectoires réussies du solveur côté train ; mesure sur celles du test (et sur les pas des trajectoires
    RÉUSSIES du pilote côté test). Témoin naïf : toutes les sortes vues, rangées par leur fréquence toutes familles confondues."""
    solveur = trajectoires(["solveur"])
    train = [r for r in solveur if r["split"] == "train" and r["réussie"]]
    test = [r for r in solveur if r["split"] == "test" and r["réussie"]]
    comptes = ComptesDePlan(train, ordre=3)
    toutes = collections.Counter(p[0] for r in train for p in r["pas_résumés"])
    naif = _rangees({s: v for s, v in toutes.items()}, "grammaire")

    def exemples(trajs):
        for r in trajs:
            sortes = [p[0] for p in r["pas_résumés"]]
            for i, s in enumerate(sortes):
                yield Exemple({"famille": r["famille"], "précédentes": sortes[:i]}, s, f"{r['source']} {r['id']} pas {i}")

    mesures = {
        "repli ordre 3 (solveur test)": couverture(lambda c: tuteur_plan(c, comptes), exemples(test)),
        "ordre 1 (solveur test)": couverture(lambda c: tuteur_plan(c, comptes, ordre=1), exemples(test)),
        "famille seule, ordre 0 (solveur test)": couverture(lambda c: tuteur_plan(c, comptes, ordre=0), exemples(test)),
        "témoin naïf : toutes les sortes par fréquence globale (solveur test)": couverture(lambda c: naif, exemples(test)),
    }
    pilote = [r for r in trajectoires(["F3-g04m", "F3-g2m", "P5-g04m", "P5-g2m"]) if r["split"] == "test" and r["réussie"]]
    mesures["repli ordre 3 (pilote, trajectoires réussies du test)"] = couverture(lambda c: tuteur_plan(c, comptes), exemples(pilote))
    mesures["témoin naïf (pilote, réussies du test)"] = couverture(lambda c: naif, exemples(pilote))
    # le plan entier : une tâche du test, l'attendu son plan compressé
    plans = ComptesDePlan(train, ordre=0)
    ex_plan = [Exemple({"famille": r["famille"]}, compresser([p[0] for p in r["pas_résumés"]]), r["id"]) for r in test]
    mesures["plan entier compressé (solveur test)"] = couverture(lambda c: tuteur_plan_entier(c, plans), ex_plan)
    par_famille = {}
    for fam in sorted({r["famille"] for r in test}):
        par_famille[fam] = {
            "pas à pas": couverture(lambda c: tuteur_plan(c, comptes), exemples([r for r in test if r["famille"] == fam])),
            "plan entier": couverture(lambda c: tuteur_plan_entier(c, plans), [e for e in ex_plan if e.contexte["famille"] == fam]),
            "plans distincts au train": len(plans.plans.get(fam, {})),
        }
    # l'écart au plan, signe d'échec : part des pas du pilote hors des 3 premières options, trajectoires réussies contre ratées
    ecart = {}
    for nom in ("P5-g04m", "F3-g2m"):
        for reussie in (True, False):
            hors, n = 0, 0
            for r in trajectoires([nom]):
                if r["split"] != "test" or r["réussie"] != reussie:
                    continue
                sortes = [p[0] for p in r["pas_résumés"]][:200]
                for i, s in enumerate(sortes):
                    rang = [o.valeur for o in tuteur_plan({"famille": r["famille"], "précédentes": sortes[:i]}, comptes)][:3]
                    hors += s not in rang
                    n += 1
            ecart[f"{nom} {'réussies' if reussie else 'ratées'}"] = {"pas": n, "hors des 3 premières": round(hors / max(n, 1), 4)}
    details = {"comptage": f"{len(train)} trajectoires réussies du solveur, côté train (jeu reflexion-v3)",
               "mesure": f"{len(test)} trajectoires réussies du solveur côté test ; partage du jeu par fichier (reflexion.taches.partage)",
               "par famille (solveur test)": par_famille, "écart au plan (pas hors des 3 premières options)": ecart,
               "sortes distinctes": len(toutes)}
    _ecrire(1, "le plan d'une tâche selon sa famille", mesures, details)
    return {"mesures": mesures, **details}


# ═══════════════════════════════ les essais d'une trajectoire ═══════════════════════════════

_DOLLAR = re.compile(r"\$\d+")
_NOEUD_NEUF = re.compile(r"#2[01]\d{8}")


def essais_de(pas: list[list]) -> list[dict]:
    """Les essais d'une trajectoire : chaque `lancer_tests` clôt un essai ; l'essai = la suite des écritures (`op:*`) depuis le dernier
    `lancer_tests` ou `rembobiner`, normalisée (les `$k` et les ids des nœuds neufs effacés), avec le retour du test.

    Exemple : [lire, op:copier « copier $1 #9 texte=3 », op:remplacer, lancer_tests « échec … »] → [{"écritures": ("<op> copier $ #9
    texte=3 </op>", "<op> remplacer #9 $ </op>"), "retour": "échec …", "indice": 3}].
    """
    sortie, courant = [], []
    for i, (sorte, action, retour, _) in enumerate(pas):
        if sorte.startswith("op:"):
            courant.append(_NOEUD_NEUF.sub("#neuf", _DOLLAR.sub("$", action)))
        elif sorte == "rembobiner":
            courant = []
        elif sorte == "lancer_tests":
            sortie.append({"écritures": tuple(courant), "retour": retour, "indice": i})
            courant = []
    return sortie


def classe_de_retour(retour: str) -> str:
    """La classe d'un retour de `lancer_tests` : « ok », « échec, tous encore » (N sur N échouent encore), « échec, certains » (k < N),
    « échec, autre cassé » (un test qui passait casse), « échec, compilation », « échec, autre ».

    Exemple : « échec : contrôle : échec — 2 sur 2 échouent encore (…) » → « échec, tous encore ».
    """
    if retour.startswith("ok"):
        return "ok"
    m = re.search(r"(\d+) sur (\d+) échouent encore", retour)
    if m:
        return "échec, tous encore" if m.group(1) == m.group(2) else "échec, certains"
    if "cassé" in retour or "casse" in retour:
        return "échec, autre cassé"
    if "compil" in retour:
        return "échec, compilation"
    return "échec, autre"


SOURCES_BOUCLE = ("F3-g04m", "F3-g2m", "F3-g2m-sansfaits", "P5-g04m", "P5-g2m", "P5-g04m-aucun", "F2-c3-g04m", "F2-c3-g2m")


# ═══════════════════════════════ r7 — le budget ═══════════════════════════════
#
# À un point de contrôle (après n pas sans avoir rendu), le tuteur offre deux options, « continuer » et « arrêter » (abandonner ou demander),
# scorées par la probabilité que la tâche réussisse encore, estimée par des comptes sur d'autres trajectoires selon : la famille, la tranche
# de n, le nombre d'essais répétés à l'identique (un essai = les écritures entre deux `lancer_tests`), la part des 50 derniers pas hors des
# trois premières options du plan (r1).

POINTS_DE_CONTROLE = (25, 50, 100, 200, 400, 800)


def tranche_de_pas(n: int) -> str:
    return next((f"≤{b}" for b in POINTS_DE_CONTROLE if n <= b), ">800")


class SignauxDeTrajectoire:
    """Les signaux d'une trajectoire à chaque point de contrôle : essais répétés, échecs de test, pas hors du plan.

    Exemple : la tâche P5 `interface_generative.py:valeur_normalisee:71:condition_niée:3721` au pas 100 → {"répétés": 4, "échecs": 5,
    "hors plan": 0.42} : le pilote rejoue `copier texte=1` sur un littéral qui n'est pas le site.
    """

    def __init__(self, plan: ComptesDePlan):
        self.plan = plan
        self._memo: dict = {}

    def _top3(self, famille: str, precedentes: tuple) -> tuple:
        cle = (famille, precedentes)
        if cle not in self._memo:
            self._memo[cle] = tuple(o.valeur for o in tuteur_plan({"famille": famille, "précédentes": list(precedentes)}, self.plan)[:3])
        return self._memo[cle]

    def a(self, r: dict, n: int) -> dict:
        pas = r["pas_résumés"][:n]
        essais = essais_de(pas)
        vus, repetes = set(), 0
        for e in essais:
            if e["écritures"] and e["écritures"] in vus:
                repetes += 1
            vus.add(e["écritures"])
        echecs = sum(not e["retour"].startswith("ok") for e in essais)
        sortes = [p[0] for p in pas]
        debut = max(0, n - 50)
        hors = sum(sortes[i] not in self._top3(r["famille"], tuple(([PLAN_TETE] * 3 + sortes[:i])[-3:])) for i in range(debut, len(sortes)))
        return {"famille": r["famille"], "n": n, "répétés": repetes, "échecs": echecs,
                "hors plan": hors / max(1, len(sortes) - debut)}


def cle_de_budget(s: dict, niveau: int) -> tuple:
    """La clé des comptes du budget, du plus fin (niveau 3) au plus grossier (niveau 0)."""
    rep = min(s["répétés"], 2)
    hors = "hors≥30%" if s["hors plan"] >= 0.3 else ("hors≥10%" if s["hors plan"] >= 0.1 else "dans le plan")
    cles = [(s["famille"],), (s["famille"], tranche_de_pas(s["n"])), (s["famille"], tranche_de_pas(s["n"]), rep),
            (s["famille"], tranche_de_pas(s["n"]), rep, hors)]
    return cles[niveau]


class ComptesDeBudget:
    """P(la tâche réussit | signaux au point de contrôle), par comptes avec repli (au moins 20 trajectoires au niveau retenu)."""

    def __init__(self, exemples: list[tuple[dict, bool]], minimum: int = 20):
        self.minimum = minimum
        self.comptes: dict = collections.defaultdict(lambda: [0, 0])
        for s, reussie in exemples:
            for niveau in range(4):
                c = self.comptes[cle_de_budget(s, niveau)]
                c[0] += reussie
                c[1] += 1

    def proba(self, s: dict) -> float:
        for niveau in (3, 2, 1, 0):
            c = self.comptes.get(cle_de_budget(s, niveau))
            if c and c[1] >= self.minimum:
                return (c[0] + 0.5) / (c[1] + 1)
        return 0.5


def tuteur_budget(contexte: dict, comptes: ComptesDeBudget) -> list[Option]:
    """r7 : continuer ou arrêter, au point de contrôle décrit par `contexte` (les signaux de `SignauxDeTrajectoire.a`).

    Exemple : {"famille": "réparation", "n": 200, "répétés": 2, "échecs": 9, "hors plan": 0.4} → [arrêter 0.99, continuer 0.01].
    """
    p = comptes.proba(contexte)
    return _rangees({"continuer": p, "arrêter": 1 - p}, "historique")


def points_de_controle(trajs: list[dict], signaux: SignauxDeTrajectoire) -> list[tuple[dict, bool, dict]]:
    """Pour chaque trajectoire, un point de contrôle à chaque n de POINTS_DE_CONTROLE qu'elle dépasse sans avoir fini : (signaux, réussie,
    trajectoire)."""
    sortie = []
    for r in trajs:
        for n in POINTS_DE_CONTROLE:
            if r["pas"] > n:
                sortie.append((signaux.a(r, n), r["réussie"], r))
    return sortie


def regle_d_arret(regle: str, s: dict, comptes: ComptesDeBudget | None, p95: dict) -> bool:
    if regle == "jamais (la borne de 1 500 pas)":
        return False
    if regle == "au-delà du p95 des réussites de la famille":
        return s["n"] > p95.get(s["famille"], 10 ** 9)
    if regle == "un essai répété à l'identique":
        return s["répétés"] >= 1
    if regle == "deux essais répétés":
        return s["répétés"] >= 2
    if regle == "hors du plan ≥ 30 % des 50 derniers pas":
        return s["hors plan"] >= 0.3
    if regle.startswith("comptes : P(réussite) <"):
        return comptes.proba(s) < float(regle.split("<")[1])
    raise ValueError(regle)


def bilan_des_regles(points: list[tuple[dict, bool, dict]], comptes: ComptesDeBudget, p95: dict, regles: list[str]) -> dict:
    """Pour chaque règle : la tâche est arrêtée au premier point de contrôle où la règle dit « arrêter » ; on compte les tâches ratées
    arrêtées (et les pas épargnés), les tâches réussies arrêtées à tort, et les tâches à la borne prévues (et à quel pas)."""
    par_tache: dict = collections.defaultdict(list)
    for s, reussie, r in points:
        par_tache[(r["source"], r["id"])].append((s, reussie, r))
    sortie = {}
    for regle in regles:
        d: collections.Counter = collections.Counter()
        pas_de_detection = []
        for liste in par_tache.values():
            r = liste[0][2]
            arret = next((s["n"] for s, _, _ in liste if regle_d_arret(regle, s, comptes, p95)), None)
            if r["réussie"]:
                d["réussies"] += 1
                d["réussies arrêtées à tort"] += arret is not None
            else:
                d["ratées"] += 1
                if arret is not None:
                    d["ratées arrêtées"] += 1
                    d["pas épargnés (ratées)"] += r["pas"] - arret
            if r["borne"]:
                d["à la borne"] += 1
                if arret is not None:
                    d["à la borne prévues"] += 1
                    pas_de_detection.append(arret)
        sortie[regle] = {**d, "pas de détection des tâches à la borne (médiane)":
                         statistics.median(pas_de_detection) if pas_de_detection else None}
    return sortie


def _p95_des_reussites(trajs: list[dict]) -> dict:
    par = collections.defaultdict(list)
    for r in trajs:
        if r["réussie"]:
            par[r["famille"]].append(r["pas"])
    return {f: sorted(v)[int(0.95 * (len(v) - 1))] for f, v in par.items()}


REGLES_D_ARRET = ["jamais (la borne de 1 500 pas)", "au-delà du p95 des réussites de la famille", "un essai répété à l'identique",
                  "deux essais répétés", "hors du plan ≥ 30 % des 50 derniers pas", "comptes : P(réussite) < 0.05",
                  "comptes : P(réussite) < 0.02"]


def mesurer_r7() -> dict:
    """r7 : (a) comptes sur les tâches du dev de toutes les boucles, mesure sur celles du test ; (b) l'exemple clé : prévoir les 157 tâches
    de réparation de P5 `g04m` qui vont à la borne de 1 500 pas, avec des comptes tirés des AUTRES boucles seulement (partage par modèle)."""
    solveur = [r for r in trajectoires(["solveur"]) if r["split"] == "train" and r["réussie"]]
    signaux = SignauxDeTrajectoire(ComptesDePlan(solveur, ordre=3))
    boucles = trajectoires(SOURCES_BOUCLE)
    dev = [r for r in boucles if r["split"] == "dev"]
    test = [r for r in boucles if r["split"] == "test"]
    points_dev = points_de_controle(dev, signaux)
    points_test = points_de_controle(test, signaux)
    comptes = ComptesDeBudget([(s, ok) for s, ok, _ in points_dev])
    p95_dev = _p95_des_reussites(dev)
    ex = [Exemple(s, "continuer" if ok else "arrêter", f"{r['source']} {r['id']} pas {s['n']}") for s, ok, r in points_test]
    mesures = {"comptes avec repli (boucles, dev → test)": couverture(lambda c: tuteur_budget(c, comptes), ex, ks=(1, 2)),
               "témoin naïf : toujours continuer": couverture(lambda c: [Option("continuer", 1.0, "état"), Option("arrêter", 0.0, "état")],
                                                              ex, ks=(1, 2))}
    bilan_a = bilan_des_regles(points_test, comptes, p95_dev, REGLES_D_ARRET)
    autres = [r for r in boucles if r["source"] != "P5-g04m"]
    p5 = [r for r in boucles if r["source"] == "P5-g04m"]
    comptes_b = ComptesDeBudget([(s, ok) for s, ok, _ in points_de_controle(autres, signaux)])
    points_p5 = points_de_controle(p5, signaux)
    bilan_b = bilan_des_regles(points_p5, comptes_b, _p95_des_reussites(autres), REGLES_D_ARRET)
    bilan_b_rep = bilan_des_regles([x for x in points_p5 if x[2]["famille"] == "réparation"], comptes_b, _p95_des_reussites(autres),
                                   REGLES_D_ARRET)
    reparations_p5 = [r for r in p5 if r["famille"] == "réparation"]
    ex_b = [Exemple(s, "continuer" if ok else "arrêter", f"P5-g04m {r['id']} pas {s['n']}") for s, ok, r in points_p5]
    mesures["comptes des autres boucles → P5 g04m (exemple clé)"] = couverture(lambda c: tuteur_budget(c, comptes_b), ex_b, ks=(1, 2))
    details = {"comptage (a)": f"{len(points_dev)} points de contrôle de {len(dev)} tâches du dev, boucles {', '.join(SOURCES_BOUCLE)}",
               "mesure (a)": f"{len(points_test)} points de contrôle de {len(test)} tâches du test",
               "comptage (b)": f"toutes les boucles sauf P5-g04m ({len(autres)} tâches)", "mesure (b)": f"P5-g04m, {len(p5)} tâches",
               "p95 des pas des réussites par famille (dev)": p95_dev,
               "règles d'arrêt (a) dev → test": bilan_a, "règles d'arrêt (b) autres boucles → P5 g04m": bilan_b,
               "règles d'arrêt (b) autres boucles → P5 g04m, réparation seule": bilan_b_rep,
               "P5 g04m réparation": {"tâches": len(reparations_p5), "réussies": sum(r["réussie"] for r in reparations_p5),
                                      "à la borne": sum(r["borne"] for r in reparations_p5),
                                      "à la borne et réussies": sum(r["borne"] and r["réussie"] for r in reparations_p5)},
               "note": "seules les tâches qui dépassent 25 pas ont un point de contrôle ; les autres ne sont jamais arrêtées",
               "points de contrôle": POINTS_DE_CONTROLE}
    _ecrire(7, "le budget", mesures, details)
    return {"mesures": mesures, **details}


# ═══════════════════════════════ r13 — la vérification avant de rendre ═══════════════════════════════
#
# Au moment où le pilote rend « fait » la tâche entière (le dernier pas, profondeur 0), le tuteur offre « rendre fait » et « lancer_tests »
# (vérifier d'abord). L'attendu est « rendre fait » si le juge dit la tâche réussie, « lancer_tests » sinon (rendre fait à tort).

def etat_avant_de_rendre(pas: list[list]) -> dict:
    """Ce qu'on sait au moment de rendre : y a-t-il un `lancer_tests` après la dernière écriture, le dernier est-il vert, dit-il que les
    tests qui échouaient passent.

    Exemple : [… op:remplacer, lancer_tests « ok : contrôle : ok — les 2 tests qui échouaient passent … », essayer, rendre fait]
    → {"testé après la dernière écriture": True, "dernier test vert": True, "les rouges passent": True, "écritures": 2}.
    """
    derniere_ecriture = max((i for i, p in enumerate(pas) if p[0].startswith("op:")), default=-1)
    tests = [(i, p[2]) for i, p in enumerate(pas) if p[0] == "lancer_tests"]
    apres = [r for i, r in tests if i > derniere_ecriture]
    dernier = tests[-1][1] if tests else ""
    return {"testé après la dernière écriture": bool(apres), "dernier test vert": dernier.startswith("ok"),
            "dernier test vert après la dernière écriture": bool(apres) and apres[-1].startswith("ok"),
            "les rouges passent": "qui échouaient passent" in dernier, "écritures": sum(p[0].startswith("op:") for p in pas),
            "tests": len(tests), "rembobinés": sum(p[0] == "rembobiner" for p in pas)}


def tuteur_verification(contexte: dict, regle: str = "vert après la dernière écriture") -> list[Option]:
    """r13 : avant de rendre « fait », vérifier ou non.

    Exemple : {"famille": "réparation", "dernier test vert après la dernière écriture": False, …} → [lancer_tests 1.0, rendre fait 0.0] ;
    après un `lancer_tests` vert qui suit la dernière écriture → [rendre fait 1.0, lancer_tests 0.0].
    Ce qu'elle fait : applique la règle nommée ; « vert après la dernière écriture » est la règle par défaut (aucune donnée apprise).
    """
    if regle == "toujours rendre (témoin)":
        ok = True
    elif regle == "dernier test vert":
        ok = contexte["dernier test vert"]
    elif regle == "vert après la dernière écriture":
        ok = contexte["dernier test vert après la dernière écriture"] or (contexte["écritures"] == 0 and contexte["tests"] == 0)
    elif regle == "vert après la dernière écriture, et les rouges passent (réparation, faute)":
        ok = contexte["dernier test vert après la dernière écriture"] or (contexte["écritures"] == 0 and contexte["tests"] == 0)
        if contexte["famille"] in ("réparation", "faute"):
            ok = ok and contexte["les rouges passent"]
    else:
        raise ValueError(regle)
    return _rangees({"rendre fait": 1.0 if ok else 0.0, "lancer_tests": 0.0 if ok else 1.0}, "état")


REGLES_DE_VERIFICATION = ("toujours rendre (témoin)", "dernier test vert", "vert après la dernière écriture",
                          "vert après la dernière écriture, et les rouges passent (réparation, faute)")


def mesurer_r13() -> dict:
    """r13 : tous les « rendre fait » finaux des boucles (dev et test : les règles n'apprennent rien) ; par règle, les rendus à tort
    attrapés et les rendus justes retardés d'un `lancer_tests`."""
    exemples = []
    for r in trajectoires(SOURCES_BOUCLE):
        pas = r["pas_résumés"]
        if not pas or pas[-1][0] != "rendre fait" or pas[-1][3] != 0:
            continue
        ctx = {"famille": r["famille"], **etat_avant_de_rendre(pas[:-1])}
        exemples.append(Exemple(ctx, "rendre fait" if r["réussie"] else "lancer_tests", f"{r['source']} {r['id']}"))
    mesures, bilans = {}, {}
    for regle in REGLES_DE_VERIFICATION:
        mesures[regle] = couverture(lambda c, regle=regle: tuteur_verification(c, regle), exemples, ks=(1, 2))
        b: dict = collections.defaultdict(collections.Counter)
        for e in exemples:
            dit = tuteur_verification(e.contexte, regle)[0].valeur == "rendre fait"
            for cle in ("toutes", e.contexte["famille"]):
                b[cle]["rendus justes"] += e.attendu == "rendre fait"
                b[cle]["rendus à tort"] += e.attendu != "rendre fait"
                b[cle]["rendus à tort attrapés"] += (e.attendu != "rendre fait") and not dit
                b[cle]["rendus justes retardés"] += (e.attendu == "rendre fait") and not dit
        bilans[regle] = {k: dict(v) for k, v in b.items()}
    principale = "vert après la dernière écriture, et les rouges passent (réparation, faute)"
    mesures = {principale: mesures[principale], **{k: v for k, v in mesures.items() if k != principale}}
    details = {"exemples": f"{len(exemples)} « rendre fait » finaux des boucles {', '.join(SOURCES_BOUCLE)} (dev + test)",
               "par règle": bilans}
    _ecrire(13, "la vérification avant de rendre", mesures, details)
    return {"mesures": mesures, **details}


# ═══════════════════════════════ r22 — la prédiction avant l'action ═══════════════════════════════
#
# Avant chaque `lancer_tests`, le tuteur écrit ce qu'il attend : la classe du retour (`classe_de_retour`). Il sait : la famille, si c'est
# le premier test de la tâche, si cet essai (mêmes écritures) a déjà été testé et ce qu'il avait donné, le nombre d'écritures de l'essai,
# si l'essai écrit une valeur qu'une note a retenue.

_PAIRE = re.compile(r"(\S+?)=(\"[^\"]*\"|\S+)")


def valeurs_notees(pas: list[list]) -> set[str]:
    """Les valeurs des paires `clé=valeur` des notes déjà prises (sauf `fonction_fautive`, qui ne s'écrit jamais)."""
    sortie = set()
    for p in pas:
        if p[0].startswith("noter:"):
            for k, v in _PAIRE.findall(p[1]):
                if k != "fonction_fautive":
                    sortie.add(v.strip('"'))
    return sortie


def contextes_de_test(r: dict) -> list[tuple[dict, str]]:
    """Pour chaque `lancer_tests` d'une trajectoire : (contexte de la prédiction, classe du retour)."""
    pas = r["pas_résumés"]
    sortie, vus, courant = [], {}, []
    for i, p in enumerate(pas):
        if p[0].startswith("op:"):
            courant.append(_NOEUD_NEUF.sub("#neuf", _DOLLAR.sub("$", p[1])))
        elif p[0] == "rembobiner":
            courant = []
        elif p[0] == "lancer_tests":
            ecritures = tuple(courant)
            notees = valeurs_notees(pas[:i])
            ecrit_note = any(any(f"={v}" in e or f'="{v}"' in e for v in notees) for e in ecritures)
            ctx = {"famille": r["famille"], "premier": not any(q[0] == "lancer_tests" for q in pas[:i]),
                   "déjà testé": vus.get(ecritures), "écritures": min(len(ecritures), 3), "écrit une valeur notée": ecrit_note}
            classe = classe_de_retour(p[2])
            sortie.append((ctx, classe))
            vus[ecritures] = classe
            courant = []
    return sortie


def cle_de_prediction(c: dict, niveau: int) -> tuple:
    cles = [(), (c["famille"],), (c["famille"], c["premier"]), (c["famille"], c["premier"], c["écritures"]),
            (c["famille"], c["premier"], c["écritures"], c["écrit une valeur notée"])]
    return cles[niveau]


class ComptesDePrediction:
    def __init__(self, exemples: list[tuple[dict, str]], minimum: int = 10):
        self.minimum = minimum
        self.comptes: dict = collections.defaultdict(collections.Counter)
        for c, classe in exemples:
            for n in range(5):
                self.comptes[cle_de_prediction(c, n)][classe] += 1

    def distribution(self, c: dict, niveau_max: int = 4) -> dict[str, float]:
        for n in range(niveau_max, -1, -1):
            d = self.comptes.get(cle_de_prediction(c, n))
            if d and sum(d.values()) >= self.minimum:
                total = sum(d.values())
                return {k: v / total for k, v in d.items()}
        return {}


def tuteur_prediction(contexte: dict, comptes: ComptesDePrediction, niveau_max: int = 4, repetition: bool = True) -> list[Option]:
    """r22 : le retour attendu du prochain `lancer_tests`.

    Exemple : {"famille": "réparation", "premier": False, "déjà testé": "échec, tous encore", "écritures": 2, …} → [échec, tous encore
    0.99, …] (le même essai rejoué donne le même texte, donc le même verdict) ; {"famille": "réparation", "premier": True, …} → [échec, tous
    encore 0.84, échec, autre 0.1, …].
    """
    d = comptes.distribution(contexte, niveau_max)
    if repetition and contexte.get("déjà testé"):
        d = {k: 0.01 * v for k, v in d.items()}
        d[contexte["déjà testé"]] = 0.99
    return _rangees(d, "historique")


def mesurer_r22() -> dict:
    """r22 : comptes sur les `lancer_tests` des tâches du dev (toutes les boucles), mesure sur ceux du test ; surprises = prédictions à
    90 % ou plus démenties."""
    boucles = trajectoires(SOURCES_BOUCLE)
    dev = [x for r in boucles if r["split"] == "dev" for x in contextes_de_test(r)]
    test = [(c, k, r) for r in boucles if r["split"] == "test" for c, k in contextes_de_test(r)]
    comptes = ComptesDePrediction(dev)
    ex = [Exemple(c, k, f"{r['source']} {r['id']}") for c, k, r in test]
    mesures = {
        "comptes complets + essai répété": couverture(lambda c: tuteur_prediction(c, comptes), ex, ks=(1, 2, 5)),
        "comptes complets sans la répétition": couverture(lambda c: tuteur_prediction(c, comptes, repetition=False), ex, ks=(1, 2, 5)),
        "famille seule": couverture(lambda c: tuteur_prediction(c, comptes, niveau_max=1, repetition=False), ex, ks=(1, 2, 5)),
        "témoin naïf : fréquence globale": couverture(lambda c: tuteur_prediction(c, comptes, niveau_max=0, repetition=False), ex,
                                                       ks=(1, 2, 5)),
    }
    neufs = [e for e in ex if not e.contexte["déjà testé"]]
    mesures["comptes complets, essais neufs seulement"] = couverture(lambda c: tuteur_prediction(c, comptes), neufs, ks=(1, 2, 5))
    mesures["témoin naïf, essais neufs seulement"] = couverture(lambda c: tuteur_prediction(c, comptes, niveau_max=0, repetition=False),
                                                              neufs, ks=(1, 2, 5))
    surprises, sures = 0, 0
    surprises_par_cas: collections.Counter = collections.Counter()
    for e in ex:
        o = tuteur_prediction(e.contexte, comptes)
        if o and o[0].score >= 0.9:
            sures += 1
            if o[0].valeur != e.attendu:
                surprises += 1
                surprises_par_cas[("essai répété" if e.contexte["déjà testé"] else "neuf", o[0].valeur, e.attendu)] += 1
    repetes = [e for e in ex if e.contexte["déjà testé"]]
    details = {"comptage": f"{len(dev)} lancer_tests des tâches du dev", "mesure": f"{len(ex)} lancer_tests des tâches du test",
               "classes au test": dict(collections.Counter(e.attendu for e in ex)),
               "prédictions à ≥ 90 %": sures, "surprises (≥ 90 % et démenties)": surprises,
               "surprises par cas": {" | ".join(map(str, k)): v for k, v in surprises_par_cas.most_common(10)},
               "lancer_tests d'un essai déjà testé (test)": len(repetes),
               "dont même verdict": sum(e.contexte["déjà testé"] == e.attendu for e in repetes)}
    _ecrire(22, "la prédiction avant l'action", mesures, details)
    return {"mesures": mesures, **details}


# ═══════════════════════════════ r25 — la confiance par sorte de décision ═══════════════════════════════
#
# Une décision d'écriture (une opération dans un essai) est juste quand le `lancer_tests` qui clôt l'essai est vert. Le tuteur tient le
# taux de réussite par (famille, sorte de décision), compté sur le dev ; il offre « agir » (score = taux) et « vérifier » (1 − taux) : dans
# une sorte faible, la vérification passe devant.

def sorte_de_decision(action: str) -> str:
    """La sorte d'une décision d'écriture : le verbe et la clé (ou le type créé, ou le rôle lié).

    Exemple : « <op> copier $1 #41216 opérateurs#1="==" </op> » → « copier opérateurs » ; « <op> créer $1 nom dans=#7 nom=m … </op> »
    → « créer nom » ; « <op> lier #19818 paramètre#2 $2 </op> » → « lier paramètre » ; « <op> remplacer #9 $1 </op> » → « remplacer ».
    """
    mots = action.replace("</op>", "").split()[1:]
    if not mots:
        return "?"
    verbe = mots[0]
    if verbe == "copier":
        cle = next((k for k, _ in _PAIRE.findall(" ".join(mots[2:])) if not k.startswith("#")), "")
        return f"copier {re.sub(r'#\d+', '', cle)}".strip()
    if verbe == "créer":
        return f"créer {mots[2]}" if len(mots) > 2 else "créer"
    if verbe in ("lier", "délier") and len(mots) > 2:
        return f"{verbe} {re.sub(r'#\d+', '', mots[2])}"
    return verbe


def decisions_jugees(r: dict, neufs_seulement: bool = False) -> list[tuple[str, bool]]:
    """Les décisions d'écriture d'une trajectoire avec leur issue (le test qui clôt leur essai est vert), plus la décision « rendre fait »
    finale (issue = la tâche réussie). `neufs_seulement` : un essai rejoué à l'identique n'est compté qu'une fois."""
    sortie, courant, textes, vus = [], [], [], set()
    for p in r["pas_résumés"]:
        if p[0].startswith("op:"):
            courant.append(sorte_de_decision(p[1]))
            textes.append(_NOEUD_NEUF.sub("#neuf", _DOLLAR.sub("$", p[1])))
        elif p[0] == "rembobiner":
            courant, textes = [], []
        elif p[0] == "lancer_tests":
            ok = p[2].startswith("ok")
            if not (neufs_seulement and tuple(textes) in vus):
                sortie += [(s, ok) for s in courant]
            vus.add(tuple(textes))
            courant, textes = [], []
    if r["pas_résumés"] and r["pas_résumés"][-1][0] == "rendre fait":
        sortie.append(("rendre fait", r["réussie"]))
    return sortie


class TauxParSorte:
    def __init__(self, trajs: list[dict], minimum: int = 30):
        self.minimum = minimum
        self.c: dict = collections.defaultdict(lambda: [0, 0])
        for r in trajs:
            for s, ok in decisions_jugees(r):
                for cle in ((r["famille"], s), ("*", s), (r["famille"],), ()):
                    self.c[cle][0] += ok
                    self.c[cle][1] += 1

    def taux(self, famille: str, sorte: str) -> float:
        for cle in ((famille, sorte), ("*", sorte), (famille,), ()):
            v = self.c.get(cle)
            if v and v[1] >= self.minimum:
                return v[0] / v[1]
        return 0.5


def tuteur_confiance(contexte: dict, taux: TauxParSorte) -> list[Option]:
    """r25 : agir ou vérifier d'abord, pour une décision de sorte connue.

    Exemple : {"famille": "réparation", "sorte": "copier texte"} → [vérifier 0.81, agir 0.19] ; {"famille": "paramètre", "sorte":
    "créer paramètre"} → [agir 0.99, vérifier 0.01].
    """
    t = taux.taux(contexte["famille"], contexte["sorte"])
    return _rangees({"agir": t, "vérifier": 1 - t}, "historique")


def mesurer_r25() -> dict:
    """r25 : taux comptés sur les tâches du dev de toutes les boucles, mesurés sur celles du test : couverture à 1 (la décision « agir /
    vérifier » juste), score de Brier du taux, et la table des taux par sorte (au moins 30 décisions)."""
    boucles = trajectoires(SOURCES_BOUCLE)
    dev = [r for r in boucles if r["split"] == "dev"]
    test = [r for r in boucles if r["split"] == "test"]
    taux = TauxParSorte(dev)
    ex = [Exemple({"famille": r["famille"], "sorte": s}, "agir" if ok else "vérifier", f"{r['source']} {r['id']}")
          for r in test for s, ok in decisions_jugees(r)]
    global_ = TauxParSorte([])
    global_.c[()] = list(taux.c[()])
    mesures = {"taux par (famille, sorte), dev → test": couverture(lambda c: tuteur_confiance(c, taux), ex, ks=(1, 2)),
               "témoin naïf : taux global (toujours la même décision)": couverture(lambda c: tuteur_confiance(c, global_), ex, ks=(1, 2))}
    ex_neufs = [Exemple({"famille": r["famille"], "sorte": s}, "agir" if ok else "vérifier", f"{r['source']} {r['id']}")
                for r in test for s, ok in decisions_jugees(r, neufs_seulement=True)]
    mesures["taux par sorte, essais neufs seulement"] = couverture(lambda c: tuteur_confiance(c, taux), ex_neufs, ks=(1, 2))
    mesures["témoin naïf, essais neufs seulement"] = couverture(lambda c: tuteur_confiance(c, global_), ex_neufs, ks=(1, 2))

    def brier(t):
        return statistics.fmean((t.taux(e.contexte["famille"], e.contexte["sorte"]) - (e.attendu == "agir")) ** 2 for e in ex)
    table = {}
    for cle, (ok, n) in sorted(taux.c.items(), key=lambda x: -x[1][1]):
        if len(cle) == 2 and cle[0] != "*" and n >= 30:
            t_test = [e.attendu == "agir" for e in ex if (e.contexte["famille"], e.contexte["sorte"]) == cle]
            table[f"{cle[0]} · {cle[1]}"] = {"dev": f"{ok} / {n} = {ok / n:.3f}",
                                              "test": f"{sum(t_test)} / {len(t_test)}" + (f" = {sum(t_test) / len(t_test):.3f}" if t_test else "")}
    details = {"comptage": f"décisions jugées des {len(dev)} tâches du dev", "mesure": f"{len(ex)} décisions des {len(test)} tâches du test",
               "Brier (taux par sorte)": round(brier(taux), 4), "Brier (taux global)": round(brier(global_), 4),
               "table des taux (dev, puis test)": table}
    _ecrire(25, "la confiance par sorte de décision", mesures, details)
    return {"mesures": mesures, **details}


# ═══════════════════════════════ les K essais des commits (r8, r9, r11) ═══════════════════════════════

KESSAIS = {
    "commitpackft": "pilote.kessais-commits-graphe-c3-g2m.commitpackft.k8-t0.7.dev-test.trajectoires.pkl",
    "commitpackft-simples": "pilote.kessais-commits-graphe-c3-g2m.commitpackft-simples.k8-t0.7.dev-test.trajectoires.pkl",
    "cortex": "pilote.kessais-commits-graphe-c3-g2m.cortex.k8-t0.7.dev-test.trajectoires.pkl",
}
_JETON = re.compile(r"[A-Za-z_][A-Za-z0-9_]*|\d+(?:\.\d+)*|'[^'\n]*'|\"[^\"\n]*\"")


def jetons(texte: str) -> list[str]:
    """Les jetons d'un texte de code ou d'un message : identifiants, nombres (avec leurs points : « 0.2.1 »), chaînes entre guillemets."""
    return _JETON.findall(texte or "")


def mots_du_message(message: str) -> set[str]:
    """Les mots d'un message, nus et sans guillemets, en minuscules et tels quels : « Change version to '1.0.3' » → {change, version,
    1.0.3, …}."""
    sortie = set()
    for j in jetons(message):
        j = j.strip("'\"")
        sortie |= {j, j.lower()}
    return sortie


def extraire_kessais() -> dict:
    """Les K essais résumés, une fois, dans `data/tuteurs/g8_reflexion_pilotage/kessais.jsonl.gz` : une ligne par fichier de commit, avec
    pour chaque essai son verdict (arbre identique, trivial, compile), son filtre, la somme et le nombre de ses log-probabilités,
    l'empreinte de son texte rendu, les jetons qu'il ajoute et retire par rapport au fichier d'avant, le nombre de lignes changées."""
    import difflib
    import hashlib
    CACHE.mkdir(parents=True, exist_ok=True)
    compte = {}
    with gzip.open(CACHE / "kessais.jsonl.gz", "wt", encoding="utf-8") as f:
        for source, fichier in KESSAIS.items():
            with open(MESURES / fichier, "rb") as g:
                bilans = pickle.load(g)
            n = 0
            for b in bilans:
                if not b.get("essais"):
                    continue
                avant = b["avant"]
                ja = collections.Counter(jetons(avant))
                lignes_avant = avant.splitlines()
                essais = []
                for e in b["essais"]:
                    rendu = e["rendu"]
                    jr = collections.Counter(jetons(rendu))
                    changees = 0
                    if rendu != avant:
                        for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, lignes_avant, rendu.splitlines(), autojunk=False).get_opcodes():
                            if op != "equal":
                                changees += max(i2 - i1, j2 - j1)
                    essais.append({"i": e["i"], "juste": bool(e["juge"].get("ast identique")), "trivial": bool(e["juge"].get("trivial")),
                                   "compile": bool(e["juge"].get("compile")), "filtre": bool(e["filtre"].get("ok")),
                                   "lp": sum(e.get("log-probas") or [0.0]), "décisions": len(e.get("log-probas") or []),
                                   "empreinte": hashlib.sha1(rendu.encode()).hexdigest()[:12], "identique à l'avant": rendu == avant,
                                   "ajoutés": sorted((jr - ja).elements())[:80], "retirés": sorted((ja - jr).elements())[:80],
                                   "lignes changées": changees, "pas": e.get("pas"), "verdict rendu": e.get("verdict rendu")})
                f.write(json.dumps({"source": source, "id": b["id"], "split": b["split"], "message": b["message"],
                                    "avant": avant if len(avant) < 200_000 else avant[:200_000], "octets avant": len(avant),
                                    "filtre aveugle": bool((b.get("filtre aveugle") or {}).get("ok")), "avec pytest": b.get("avec pytest"),
                                    "essais": essais}, ensure_ascii=False) + "\n")
                n += 1
            compte[source] = n
            del bilans
    return compte


def kessais(sources: Iterable[str] | None = None) -> list[dict]:
    sources = set(sources) if sources else None
    return [r for r in (json.loads(x) for x in gzip.open(CACHE / "kessais.jsonl.gz", "rt", encoding="utf-8"))
            if sources is None or r["source"] in sources]


# ═══════════════════════════════ r11 — le choix entre K essais ═══════════════════════════════
#
# Le pilote a tiré K = 8 trajectoires d'un fichier de commit, chacune dans sa version ; le filtre (CommitPackFT : « compile et diffère de
# l'avant » ; Cortex : pytest du commit) écarte les essais rouges. Le tuteur range les essais verts ; l'attendu est un essai dont l'arbre est
# celui du vrai fichier d'après. Les critiques comparées (aucune n'apprend : pas de fuite) :

def _accord(essais: list[dict]) -> dict[str, int]:
    return collections.Counter(e["empreinte"] for e in essais)


def score_d_essai(e: dict, critique: str, contexte: dict) -> tuple:
    """Le score d'un essai selon la critique (plus grand = meilleur ; un tuple, comparé dans l'ordre)."""
    lp = e["lp"]
    mots = contexte["mots"]
    message = sum(1 for j in e["ajoutés"] if j.strip("'\"") in mots or j.strip("'\"").lower() in mots)
    retires_du_message = sum(1 for j in e["retirés"] if j.strip("'\"") in mots or j.strip("'\"").lower() in mots)
    accord = contexte["accord"][e["empreinte"]]
    if critique == "ordre de tirage (filtre seul)":
        return (-e["i"],)
    if critique == "log-probabilité":
        return (lp,)
    if critique == "log-probabilité par décision":
        return (lp / max(1, e["décisions"]),)
    if critique == "accord entre essais, puis log-probabilité":
        return (accord, lp)
    if critique == "probabilité du texte rendu (somme sur les essais de même texte)":
        return (contexte["masse"][e["empreinte"]], lp)
    if critique == "mots du message ajoutés, puis log-probabilité":
        return (message, lp)
    if critique == "plus petit changement, puis log-probabilité":
        return (-e["lignes changées"], lp)
    if critique == "mots du message, accord, plus petit changement, log-probabilité":
        return (message, accord, -e["lignes changées"], lp)
    if critique == "mots du message (ajoutés − retirés), plus petit changement, log-probabilité":
        return (message - retires_du_message, -e["lignes changées"], lp)
    raise ValueError(critique)


CRITIQUES = ("ordre de tirage (filtre seul)", "log-probabilité", "log-probabilité par décision", "accord entre essais, puis log-probabilité",
             "probabilité du texte rendu (somme sur les essais de même texte)",
             "mots du message ajoutés, puis log-probabilité", "plus petit changement, puis log-probabilité",
             "mots du message, accord, plus petit changement, log-probabilité",
             "mots du message (ajoutés − retirés), plus petit changement, log-probabilité")


def tuteur_choix_essai(contexte: dict, critique: str = "log-probabilité",
                       filtre: bool = True) -> list[Option]:
    """r11 : les essais (leur numéro i) qui passent le filtre, rangés par la critique.

    Exemple : `commit:cea8c10:setup.py`, « Increment version to 0.2.1 (unreleased) … » ; verts 0 (−15,5, écrit '0.1.0'), 1, 2 (−3,0,
    '0.1'), 4, 6 (−4,9, '0.2.1'), 7 (−4,4, '0.2.2') → la critique « mots du message » met l'essai 6 en tête (il ajoute « 0.2.1 », mot du
    message) ; « log-probabilité » met l'essai 2.
    Ce qu'elle fait : contexte = {"essais": [...], "message": str} (une ligne de `kessais`) ; le rang devient un score décroissant.
    """
    essais = [e for e in contexte["essais"] if e["filtre"] or not filtre]
    masse: dict[str, float] = collections.defaultdict(float)
    for e in essais:
        masse[e["empreinte"]] += math.exp(max(e["lp"], -700.0))
    ctx = {"mots": mots_du_message(contexte["message"]), "accord": _accord(essais), "masse": masse}
    ranges = sorted(essais, key=lambda e: score_d_essai(e, critique, ctx), reverse=True)
    n = len(ranges)
    return [Option(e["i"], float(n - k), "état") for k, e in enumerate(ranges)]


def mesurer_r11() -> dict:
    """r11 : les fichiers où au moins un des 8 essais a l'arbre du vrai fichier d'après (non trivial) ; couverture à 1 = le fichier gardé
    est juste. Par source ; aucune critique n'apprend (les deux côtés, dev et test, sont mesurés)."""
    mesures, details = {}, {}
    juste = lambda i, attendu: i in attendu  # noqa: E731
    for source in ("commitpackft", "commitpackft-simples", "cortex"):
        fichiers = kessais([source])
        ex = []
        for r in fichiers:
            justes = frozenset(e["i"] for e in r["essais"] if e["juste"] and not e["trivial"])
            if justes:
                ex.append(Exemple(r, justes, r["id"]))
        details[source] = {"fichiers": len(fichiers), "fichiers avec un essai juste non trivial": len(ex)}
        if not ex:
            continue
        for critique in CRITIQUES:
            mesures[f"{source} · {critique}"] = couverture(lambda c, critique=critique: tuteur_choix_essai(c, critique), ex, ks=(1, 2, 8),
                                                          egal=juste)
        mesures[f"{source} · sans filtre, log-probabilité"] = couverture(lambda c: tuteur_choix_essai(c, "log-probabilité", filtre=False),
                                                                         ex, ks=(1, 2, 8), egal=juste)
        details[source]["justes gardés à 1 par critique"] = {
            c: round(mesures[f"{source} · {c}"]["couverture"]["1"] * len(ex)) for c in CRITIQUES}
        details[source]["cas"] = [{"id": e.provenance, "message": e.contexte["message"][:90], "justes": sorted(e.attendu),
                                   "gardé (mots du message)": tuteur_choix_essai(e.contexte, "mots du message ajoutés, puis log-probabilité")[0].valeur,
                                   "gardé (log-probabilité)": tuteur_choix_essai(e.contexte, "log-probabilité")[0].valeur}
                                  for e in ex]
    principale = "commitpackft · log-probabilité"
    mesures = {principale: mesures[principale], **{k: v for k, v in mesures.items() if k != principale}}
    _ecrire(11, "le choix entre K essais", mesures, details)
    return {"mesures": mesures, **details}


# ═══════════════════════════════ r9 — la question à l'humain ═══════════════════════════════
#
# Avant d'agir sur un fichier de commit, le tuteur offre « agir » et « demander ». « Demander » est la bonne option quand une valeur neuve du
# commit n'est dans aucune liste que le pilote sait pointer (le message, le fichier d'avant, les natifs, la bibliothèque : la borne du
# réessai, `pilote.kessais-borne.json`). Ce que le tuteur lit avant d'agir : le message et le fichier d'avant ; en variante, aussi les K
# essais déjà joués (s'ils s'accordent, si l'un ajoute un mot du message). Une seconde liste nomme la sorte de valeur à demander.

MOTS_VIDES = {"the", "a", "an", "to", "of", "in", "for", "and", "on", "with", "from", "by", "is", "it", "this", "that", "as", "at", "be",
              "le", "la", "les", "de", "des", "du", "un", "une", "et", "à", "en", "dans", "pour", "sur", "par"}


def traits_de_demande(message: str, avant: str, essais: list[dict] | None = None) -> dict:
    """Les traits discrets qu'on lit avant d'agir (et, en variante, après K essais).

    Exemple : « Change version number to '1.0.3' » sur un `setup.py` qui contient `version='1.0.2'` → {"nombre": True, "guillemets": True,
    "verbe": "change", "mots dans le fichier": "moitié+", "longueur": "≤8", …}.
    """
    mots = [j.strip("'\"") for j in jetons(message)]
    contenu = [m for m in mots if m.lower() not in MOTS_VIDES and len(m) > 2]
    ja = set(jetons(avant)) | {j.strip("'\"") for j in jetons(avant)}
    dans = sum(m in ja or m.lower() in ja for m in contenu) / max(1, len(contenu))
    t = {"nombre": bool(re.search(r"\d", message)), "version": bool(re.search(r"\d+\.\d+", message)),
         "guillemets": bool(re.search(r"['\"`]", message)),
         "verbe": (mots[0].lower() if mots else "?") if (mots and mots[0].lower() in VERBES_DE_COMMIT) else "autre",
         "mots dans le fichier": "aucun" if dans == 0 else ("moitié+" if dans >= 0.5 else "quelques"),
         "longueur": "≤4" if len(mots) <= 4 else ("≤8" if len(mots) <= 8 else ("≤16" if len(mots) <= 16 else ">16")),
         "fichier": "≤1k" if len(avant) <= 1000 else ("≤5k" if len(avant) <= 5000 else ">5k")}
    if essais is not None:
        verts = [e for e in essais if e["filtre"]]
        mm = mots_du_message(message)
        t["essais verts"] = "0" if not verts else ("≤3" if len(verts) <= 3 else ">3")
        t["textes distincts"] = "≤2" if len({e["empreinte"] for e in essais}) <= 2 else ">2"
        t["un essai écrit un mot du message"] = any(j.strip("'\"") in mm for e in essais for j in e["ajoutés"])
    return t


VERBES_DE_COMMIT = {"add", "fix", "change", "update", "remove", "bump", "increase", "increment", "use", "make", "set", "rename", "move",
                    "delete", "refactor", "improve", "allow", "support", "version", "release", "prepare", "advance", "disable", "enable",
                    "revert", "merge", "drop", "replace", "clean", "ajoute", "corrige", "retire", "phase"}


class BayesNaif:
    """Un classifieur bayésien naïf sur des traits discrets (lissage de Laplace) : P(classe | traits)."""

    def __init__(self, exemples: list[tuple[dict, str]]):
        self.classes = collections.Counter(c for _, c in exemples)
        self.comptes: dict = collections.defaultdict(collections.Counter)
        self.valeurs: dict = collections.defaultdict(set)
        for t, c in exemples:
            for k, v in t.items():
                self.comptes[(c, k)][v] += 1
                self.valeurs[k].add(v)

    def probas(self, t: dict) -> dict[str, float]:
        n = sum(self.classes.values())
        logs = {}
        for c, nc in self.classes.items():
            s = math.log((nc + 1) / (n + len(self.classes)))
            for k, v in t.items():
                s += math.log((self.comptes[(c, k)][v] + 1) / (nc + len(self.valeurs[k]) + 1))
            logs[c] = s
        m = max(logs.values()) if logs else 0.0
        z = sum(math.exp(x - m) for x in logs.values())
        return {c: math.exp(x - m) / z for c, x in logs.items()}


def tuteur_question(contexte: dict, modele: BayesNaif) -> list[Option]:
    """r9 : agir ou demander à l'humain, pour un fichier de commit.

    Exemple : « Change version number to '1.0.3' » → [agir 0.7, demander 0.3] (la valeur est dans le message) ; « Fix memory leak in
    cache » → [demander 0.9, agir 0.1].
    Ce qu'elle fait : contexte = {"traits": traits_de_demande(...)} ; les probabilités du bayésien naïf.
    """
    p = modele.probas(contexte["traits"])
    return _rangees({"agir": p.get("agir", 0.0), "demander": p.get("demander", 0.0)}, "historique")


def tuteur_valeur_a_demander(contexte: dict, comptes: dict) -> list[Option]:
    """r9, seconde liste : la sorte de la valeur à nommer dans la question (« Quelle valeur pour le littéral … ? »), rangée par les comptes
    (verbe du message → sorte de la première valeur manquante), repli sur les comptes toutes valeurs confondues.

    Exemple : verbe « add » → [(texte, littéral) 0.45, (nom, nom) 0.12, (nom, attribut) 0.08, …].
    """
    c = comptes.get(contexte["traits"]["verbe"]) or comptes.get("*", {})
    total = sum(c.values()) or 1
    scores = {k: v / total for k, v in c.items()}
    for k, v in comptes.get("*", {}).items():
        scores.setdefault(k, 1e-3 * v / max(1, sum(comptes["*"].values())))
    return _rangees(scores, "historique")


def mesurer_r9() -> dict:
    """r9 : bayésien naïf compté sur le dev (CommitPackFT ≤ 40 opérations et Cortex), mesuré sur le test. Témoin naïf : toujours la
    classe majoritaire du dev. L'exemple clé : sur Cortex, 7 / 331 fichiers seulement sont couverts."""
    borne = json.loads((MESURES / "pilote.kessais-borne.json").read_text(encoding="utf-8"))
    infos = {}
    for cle in ("cortex", "commitpackft ≤ 40 opérations"):
        for x in borne[cle]["fichiers"]:
            infos[(("cortex" if cle == "cortex" else "commitpackft"), x["id"])] = x
    lignes = [r for r in kessais(["cortex", "commitpackft"]) if (r["source"], r["id"]) in infos]

    def exemples(avec_essais: bool, split: str, source: str | None = None):
        sortie = []
        for r in lignes:
            if r["split"] != split or (source and r["source"] != source):
                continue
            x = infos[(r["source"], r["id"])]
            t = traits_de_demande(r["message"], r["avant"], r["essais"] if avec_essais else None)
            t["source"] = r["source"]
            sortie.append(Exemple({"traits": t, "manquante": tuple(x["manquantes"][0][:2]) if x["manquantes"] else None},
                                  "agir" if x["couvert"] else "demander", r["id"]))
        return sortie
    mesures, details = {}, {}

    def restreint(ex, cles):
        return [Exemple({**e.contexte, "traits": {k: e.contexte["traits"][k] for k in cles}}, e.attendu, e.provenance) for e in ex]

    def exactitude(modele, ex):
        return sum(tuteur_question(e.contexte, modele)[0].valeur == e.attendu for e in ex) / max(1, len(ex))
    for source in ("commitpackft", "cortex"):
        for avec in (False, True):
            nom = "après K essais" if avec else "avant d'agir"
            dev = exemples(avec, "dev", source)
            test = exemples(avec, "test", source)
            cles = [k for k in dev[0].contexte["traits"] if k != "source"]
            modele = BayesNaif([(e.contexte["traits"], e.attendu) for e in restreint(dev, cles)])
            mesures[f"{source} · bayésien naïf, tous les traits, {nom}"] = couverture(lambda c: tuteur_question(c, modele),
                                                                                       restreint(test, cles), ks=(1, 2))
            # les traits retenus : le meilleur sous-ensemble de 1 à 3 traits SUR LE DEV (le test n'est lu qu'après)
            import itertools
            choix = max((exactitude(BayesNaif([(e.contexte["traits"], e.attendu) for e in restreint(dev, ks)]), restreint(dev, ks)), ks)
                        for n in (1, 2, 3) for ks in itertools.combinations(cles, n))
            retenus = list(choix[1])
            modele_r = BayesNaif([(e.contexte["traits"], e.attendu) for e in restreint(dev, retenus)])
            mesures[f"{source} · bayésien naïf, traits retenus sur le dev, {nom}"] = couverture(
                lambda c: tuteur_question(c, modele_r), restreint(test, retenus), ks=(1, 2))
            details[f"{source} · {nom} · traits retenus (exactitude dev)"] = [retenus, round(choix[0], 4)]
            m = collections.Counter(f"attendu {e.attendu}, dit {tuteur_question(e.contexte, modele_r)[0].valeur}"
                                    for e in restreint(test, retenus))
            details[f"{source} · {nom} · matrice (traits retenus)"] = dict(m)
            if not avec:
                majoritaire = collections.Counter(e.attendu for e in dev).most_common(1)[0][0]
                mesures[f"{source} · témoin naïf : toujours « {majoritaire} » (majoritaire du dev)"] = couverture(
                    lambda c: _rangees({majoritaire: 1.0, ("agir" if majoritaire == "demander" else "demander"): 0.0}, "état"),
                    test, ks=(1, 2))
        # la seconde liste : la sorte de la valeur à demander (comptes du dev de la même source)
        comptes: dict = collections.defaultdict(collections.Counter)
        for e in exemples(False, "dev", source):
            if e.contexte["manquante"]:
                comptes[e.contexte["traits"]["verbe"]][e.contexte["manquante"]] += 1
                comptes["*"][e.contexte["manquante"]] += 1
        comptes = {k: v for k, v in comptes.items() if k == "*" or sum(v.values()) >= 30}
        test = [Exemple(e.contexte, e.contexte["manquante"], e.provenance) for e in exemples(False, "test", source) if e.contexte["manquante"]]
        mesures[f"{source} · sorte de la valeur à demander (par verbe, repli global)"] = couverture(
            lambda c, comptes=comptes: tuteur_valeur_a_demander(c, comptes), test)
        naif_global = _rangees(dict(comptes["*"]), "historique")
        mesures[f"{source} · sorte de la valeur, fréquence du dev de la source"] = couverture(lambda c, n=naif_global: n, test)
    principale = "commitpackft · bayésien naïf, traits retenus sur le dev, avant d'agir"
    mesures = {principale: mesures[principale], **{k: v for k, v in mesures.items() if k != principale}}
    details["comptage"] = "fichiers du dev (CommitPackFT ≤ 40 opérations 544, Cortex 172) ; mesure : ceux du test (1 384 et 159)"
    _ecrire(9, "la question à l'humain", mesures, details)
    return {"mesures": mesures, **details}


# ═══════════════════════════════ le monde du jeu reflexion-v3, lu une fois (r6, r12) ═══════════════════════════════

def extraire_monde() -> dict:
    """Lit, dans la base takalaya de `poc/` à l'instantané du jeu v3 (gel `c62cd72`, mêmes ids que les trajectoires), ce que r6 et r12
    demandent ; l'écrit dans `data/tuteurs/g8_reflexion_pilotage/monde-v3.json`. À lancer dans un processus à part (le gel se met en tête
    de `sys.path`) : `python -m tuteurs.g8_reflexion_pilotage extraire-monde`.

    Ce qu'on lit :
    - les fonctions de test (fichiers `poc/tests/`, nom `test…`) et, pour chaque fonction hors des tests, les tests qui l'atteignent par le
      graphe d'appels de takalaya (liens `appelle`) en au plus trois crans, avec leur cran (`reflexion.recherche.atteintes`) ;
    - pour chaque tâche paramètre, ordre, remplacement, faute du jeu : la liste exacte que takalaya donne (appelants de la fonction par les
      liens `appelle` entrants ; fichiers de ces appelants ; fonctions appelées par le test en au plus trois crans), et la liste naïve
      (tous les nœuds qui portent le nom de la fonction ; tous les fichiers ; toutes les fonctions du projet).
    Exemple : la tâche `paramètre:poc/code_python/convention.py:valeur_en_texte` → appelants [#20173, #20257, …, #431459] (7), même nom 23.
    """
    from pilote import code_gel
    resume = json.loads((JEU_REFLEXION / "resume.json").read_text(encoding="utf-8"))
    sha_gel, sha = resume["code de l'analyseur"]["HEAD"], resume["instantané"]
    code_gel.installer(sha_gel)
    from reflexion.module import charger
    tk = code_gel.module_de_la_reflexion(charger)
    from reflexion.monde import instantane, monde_du_poc
    from reflexion.recherche import atteintes, graphe_d_appels
    sha, dossier = instantane(sha)
    monde = monde_du_poc(tk, dossier, sha)
    t, m = monde.t, monde.m
    graphe = graphe_d_appels(monde)
    chemin_de_calque = {f: c for c, f in monde.fichiers.items()}

    def chemin(n):
        return chemin_de_calque.get(t.calque_fichier(n) or 0, "?")
    fonctions, noms = [], collections.defaultdict(list)
    for c, fichier in sorted(monde.fichiers.items()):
        for n in sorted(t.noeuds_du_fichier.get(fichier, ())):
            nom = m.name(n) or t.attribut(n, "nom")
            if nom:
                noms[nom].append(n)
            if t.type_de(n) == "fonction" and not m.is_compound(n):
                fonctions.append(n)
    qualifies = {f: monde.repondeur.qualifie(f) for f in fonctions}
    tests = {f: f"{chemin(f).removeprefix('poc/')}::{qualifies[f].replace('.', '::')}" for f in fonctions
             if chemin(f).startswith("poc/tests/") and (m.name(f) or "").startswith("test")}
    atteints: dict[str, dict[str, int]] = collections.defaultdict(dict)
    for f, ident in tests.items():
        for g, cran in atteintes(graphe, f).items():
            if cran > 0 and g in qualifies and not chemin(g).startswith("poc/tests/"):
                atteints[f"{chemin(g)}::{qualifies[g]}"][ident] = cran
    taches = {}
    appelle = t.role("appelle")
    for split in ("train", "dev", "test"):
        for ligne in gzip.open(JEU_REFLEXION / f"{split}.jsonl.gz", "rt", encoding="utf-8"):
            r = json.loads(ligne)
            if r["famille"] not in ("paramètre", "ordre", "remplacement", "faute"):
                continue
            cible = (r.get("but") or {}).get("cible")
            if cible is None:
                continue
            if r["famille"] == "faute":
                # le monde de la faute est modifié (un opérateur inversé) : ses ids peuvent différer de ceux de ce monde ; on retrouve le
                # test et la fonction fautive par leur nom
                ident = _sans_parametres(r["but"]["nom"])
                test = next((f for f, x in tests.items() if x == ident), None)
                if test is None:
                    continue
                cible = test
            d = {"famille": r["famille"], "split": split, "cible": cible, "type de la cible": t.type_de(cible), "nom": m.name(cible)}
            if r["famille"] == "faute":
                crans = atteintes(graphe, cible)
                d["examinables (cran)"] = {str(g): c for g, c in crans.items() if c > 0}
                try:
                    d["vérité"] = monde.repondeur.calque(r["fichier"], r["fonction"])
                except Exception:  # noqa: BLE001 — une fonction introuvable par son nom : la tâche est comptée sans vérité
                    d["vérité"] = None
                d["fonctions du projet"] = len([f for f in fonctions if not chemin(f).startswith("poc/tests/")])
            else:
                sites = sorted(m.sources_in_family(cible, t.stats, appelle),
                               key=lambda a: (chemin(a), (m.span(a) or (0, 0, 0))[1]))
                d["appelants"] = sites
                d["fichiers des appelants"] = list(dict.fromkeys(t.calque_fichier(a) for a in sites))
                temoin = []
                for n in noms.get(m.name(cible) or "", []):           # le témoin par le nom : chaque nœud nommé, remonté à son appel
                    x = n
                    for _ in range(2):
                        p = monde.parent(x)
                        if p is None:
                            break
                        if t.type_de(p[0]) == "appel":
                            x = p[0]
                            break
                        if t.type_de(p[0]) != "attribut":
                            break
                        x = p[0]
                    temoin.append(x)
                d["même nom"] = list(dict.fromkeys(temoin))
                d["fichiers du projet"] = len(monde.fichiers)
            taches[r["id"]] = d
    sortie = {"instantané": sha, "gel": sha_gel, "tests": len(tests), "fonctions": len(fonctions), "liste des tests": sorted(tests.values()),
              "atteints": atteints, "tâches": taches}
    CACHE.mkdir(parents=True, exist_ok=True)
    (CACHE / "monde-v3.json").write_text(json.dumps(sortie, ensure_ascii=False))
    return {"tests": len(tests), "fonctions": len(fonctions), "fonctions atteintes": len(atteints), "tâches": len(taches)}


def monde_v3() -> dict:
    return json.loads((CACHE / "monde-v3.json").read_text(encoding="utf-8"))


# ═══════════════════════════════ r6 — le test à lancer d'abord ═══════════════════════════════
#
# Après une modification d'une fonction, quel test lancer d'abord ? Le tuteur offre les tests qui atteignent la fonction par le graphe
# d'appels de takalaya (en au plus trois crans), rangés. L'attendu : un des tests que la mutation casse (le contrôle du jeu). Mesuré sur les
# tâches réparation et faute du dev et du test ; l'historique (quels tests cassent quand on mute une fonction qu'ils atteignent) est compté
# sur les tâches du train.

def _sans_parametres(identifiant: str) -> str:
    return identifiant.split("[", 1)[0]


def _mots(texte: str) -> set[str]:
    return {m for m in re.split(r"[^a-zA-Zàâäéèêëîïôöùûüç0-9]+", texte.lower()) if len(m) > 2 and m != "test"}


def tuteur_test_d_abord(contexte: dict, sensibilite: dict[str, float] | None = None, variante: str = "graphe + historique + nom"
                        ) -> list[Option]:
    """r6 : les tests à lancer, le plus utile d'abord.

    Exemple : la fonction `poc/ingestion/regles/voisinage.py::autre_parente.parente` → les 14 tests qui l'atteignent ;
    `tests/test_voisinage.py::test_une_autre_parente_accolee` (cran 1, cassé dans 60 % des mutations du train qui l'atteignent) en tête.
    Ce qu'elle fait : contexte = {"atteignants": {test: cran}, "fonction": qualifié, "tests des fichiers ciblés": [...]} ; score selon la
    variante : « cran » (le plus proche d'abord), « graphe + historique » (la part des mutations du train qu'il a vues), « graphe + nom »
    (mots communs au nom du test et à celui de la fonction), « graphe + historique + nom » (la somme).
    """
    if variante == "témoin : tests des fichiers ciblés, dans l'ordre":
        n = len(contexte["tests des fichiers ciblés"])
        return [Option(x, float(n - k), "état") for k, x in enumerate(contexte["tests des fichiers ciblés"])]
    mots_f = _mots(contexte["fonction"])
    scores = {}
    for test, cran in contexte["atteignants"].items():
        s = -0.1 * cran
        if "historique" in variante and sensibilite is not None:
            s += sensibilite.get(test, 0.2)
        if "nom" in variante:
            s += 0.3 * len(mots_f & _mots(test.split("::", 1)[1])) / max(1, len(mots_f))
        scores[test] = s
    return _rangees(scores, "exécution" if "historique" in variante else "schéma")


def mesurer_r6() -> dict:
    """r6 : sensibilité des tests comptée sur les tâches réparation et faute du train ; mesure sur celles du dev et du test."""
    monde = monde_v3()
    atteints = monde["atteints"]
    tous = monde["liste des tests"]
    solveur = [r for r in trajectoires(["solveur"], ["réparation", "faute"]) if r.get("but")]

    def rouges_de(r) -> frozenset:
        noms = {_sans_parametres(r["but"]["nom"])}
        if r.get("trace"):
            try:
                noms |= {_sans_parametres(x["test"]) for x in ast.literal_eval(r["trace"]) if x.get("test")}
            except (ValueError, SyntaxError):
                pass
        return frozenset(noms)
    vus, casses = collections.Counter(), collections.Counter()
    for r in solveur:
        if r["split"] != "train":
            continue
        att = atteints.get(f"{r['fichier']}::{r['fonction']}", {})
        rouges = rouges_de(r)
        for test in att:
            vus[test] += 1
            casses[test] += test in rouges
    sensibilite = {t: (casses[t] + 0.5) / (vus[t] + 2.5) for t in vus}
    ex, sans_atteignant = [], 0
    for r in solveur:
        if r["split"] == "train":
            continue
        att = atteints.get(f"{r['fichier']}::{r['fonction']}", {})
        rouges = rouges_de(r)
        sans_atteignant += not att
        cibles = [c for c in (r.get("cibles_pytest") or [])]
        ciblés = [t for t in tous if any(t.startswith(c.split("::")[0] + "::") for c in cibles)]
        ex.append(Exemple({"atteignants": att, "fonction": r["fonction"], "tests des fichiers ciblés": ciblés, "famille": r["famille"]},
                          rouges, r["id"]))
    egal = lambda o, attendu: o in attendu  # noqa: E731
    mesures = {}
    for variante in ("graphe + historique + nom", "graphe + historique", "graphe + nom", "cran",
                     "témoin : tests des fichiers ciblés, dans l'ordre"):
        mesures[variante] = couverture(lambda c, v=variante: tuteur_test_d_abord(c, sensibilite, v), ex, egal=egal)
    mesures["témoin : tous les tests du projet, dans l'ordre"] = couverture(
        lambda c: [Option(x, float(len(tous) - k), "grammaire") for k, x in enumerate(tous)], ex, egal=egal)
    for fam in ("réparation", "faute"):
        sous = [e for e in ex if e.contexte["famille"] == fam]
        mesures[f"{fam} · graphe + historique + nom"] = couverture(lambda c: tuteur_test_d_abord(c, sensibilite), sous, egal=egal)
    details = {"comptage": f"{sum(r['split'] == 'train' for r in solveur)} tâches réparation et faute du train (sensibilité de "
                           f"{len(sensibilite)} tests)", "mesure": f"{len(ex)} tâches du dev et du test",
               "tâches dont la fonction n'est atteinte par aucun test (graphe)": sans_atteignant,
               "tests du projet": len(tous), "note": "aucune durée par test n'est lue : le jeu ne garde que la durée des fichiers"}
    _ecrire(6, "le test à lancer d'abord", mesures, details)
    return {"mesures": mesures, **details}


# ═══════════════════════════════ r12 — la décomposition en sous-tâches ═══════════════════════════════
#
# Une tâche à N endroits s'ouvre en N sous-tâches. Le tuteur rend la liste exacte que takalaya connaît : pour ajouter un paramètre ou
# vérifier l'ordre des arguments, les appelants de la fonction (liens `appelle` entrants) ; pour remplacer une fonction par une enveloppe,
# la fonction puis les fichiers de ses appelants ; pour une faute, les fonctions que le test appelle en au plus trois crans, la plus proche
# d'abord. L'attendu : chaque sous-tâche ouverte par le solveur (pour la faute : la fonction fautive).

def tuteur_sous_taches(contexte: dict, variante: str = "takalaya") -> list[Option]:
    """r12 : les sous-tâches à ouvrir.

    Exemple : `paramètre:poc/code_python/convention.py:valeur_en_texte` → [#20173, #20257, #20297, #20362, #20493, #20509, #431459] (les 7
    appels de `valeur_en_texte`, dans l'ordre des fichiers puis du texte) ; témoin : les 23 nœuds nommés `valeur_en_texte`.
    """
    d = contexte["monde"]
    if d["famille"] == "faute":
        crans = {int(g): c for g, c in d["examinables (cran)"].items()}
        if variante == "takalaya":
            return [Option(g, -float(c) - 1e-9 * k, "schéma") for k, (g, c) in enumerate(sorted(crans.items(), key=lambda x: (x[1], x[0])))]
        return []          # témoin : toutes les fonctions du projet (compté sans liste, voir la mesure)
    if variante == "takalaya":
        liste = d["appelants"] if d["famille"] in ("paramètre", "ordre") else [d["cible"]] + d["fichiers des appelants"]
    else:
        liste = d["même nom"] if d["famille"] in ("paramètre", "ordre") else [d["cible"]] + list(range(d["fichiers du projet"]))
    deja = contexte.get("déjà ouvertes", set())
    liste = [x for x in liste if x not in deja]
    n = len(liste)
    return [Option(x, float(n - k), "schéma") for k, x in enumerate(liste)]


_CIBLE = re.compile(r"ouvrir_sous_tâche \S+ #(\d+)")


def mesurer_r12() -> dict:
    """r12 : chaque sous-tâche ouverte à la racine par le solveur (dev et test) est un exemple ; la liste exacte de takalaya contre le
    témoin par le nom. Pour la faute, un exemple par tâche : la fonction fautive parmi les fonctions examinables."""
    monde = monde_v3()["tâches"]
    ex: dict[str, list[Exemple]] = collections.defaultdict(list)
    ensembles: dict[str, list[tuple[set, set]]] = collections.defaultdict(list)
    for r in trajectoires(["solveur"], ["paramètre", "ordre", "remplacement", "faute"]):
        d = monde.get(r["id"])
        if r["split"] == "train" or d is None or not r["réussie"]:
            continue
        if r["famille"] == "faute":
            if d.get("vérité") is not None:
                ex["faute"].append(Exemple({"monde": d}, d["vérité"], r["id"]))
            continue
        cibles = [int(_CIBLE.match(p[1]).group(1)) for p in r["pas_résumés"] if p[0] == "ouvrir_sous_tâche" and p[3] == 0
                  and _CIBLE.match(p[1])]
        if r["famille"] == "ordre":       # le monde de l'ordre est modifié (deux arguments échangés) : ses ids diffèrent, on compare le nombre
            ensembles["ordre"].append(({len(cibles)}, {len(d["appelants"])}))
            continue
        for k, c in enumerate(cibles):
            ex[r["famille"]].append(Exemple({"monde": d, "déjà ouvertes": set(cibles[:k])}, c, r["id"]))
        liste = {o.valeur for o in tuteur_sous_taches({"monde": d})}
        ensembles[r["famille"]].append((set(cibles), liste))
    ordre = ensembles.pop("ordre", [])
    mesures, details = {}, {}
    details["ordre · nombre de sous-tâches = nombre d'appelants (ids non comparables : monde modifié)"] = (
        f"{sum(a == b for a, b in ordre)} / {len(ordre)}")
    for fam, liste in ex.items():
        mesures[f"{fam} · takalaya"] = couverture(lambda c: tuteur_sous_taches(c), liste)
        if fam == "paramètre":
            mesures[f"{fam} · témoin : par le nom"] = couverture(lambda c: tuteur_sous_taches(c, "témoin"), liste)
        if fam == "remplacement":
            n = statistics.median(e.contexte["monde"]["fichiers du projet"] for e in liste)
            details["remplacement · témoin : la fonction puis tous les fichiers du projet"] = {"taille de la liste": n + 1}
        if fam != "faute":
            exactes = sum(c == l for c, l in ensembles[fam])
            details[f"{fam} · listes exactement égales aux sous-tâches du solveur"] = f"{exactes} / {len(ensembles[fam])}"
        else:
            n = statistics.median(e.contexte["monde"]["fonctions du projet"] for e in liste)
            details["faute · témoin : toutes les fonctions du projet"] = {"taille de la liste": n,
                                                                         "couverture à 1 (une au hasard)": round(1 / n, 4)}
    principale = "paramètre · takalaya"
    mesures = {principale: mesures[principale], **{k: v for k, v in mesures.items() if k != principale}}
    details["mesure"] = "sous-tâches ouvertes à la racine par le solveur, tâches réussies du dev et du test"
    _ecrire(12, "la décomposition en sous-tâches", mesures, details)
    return {"mesures": mesures, **details}
