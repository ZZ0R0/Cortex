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
