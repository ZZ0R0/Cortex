"""C6 de PLAN-CODE-CONTRAINTES (§2.2 de PLAN-RAISONNEMENT) : la boucle d'auto-amélioration (itération d'experts).

À quoi ça sert : le marcheur (réseau de 2,9 M qui range les options des tuteurs à chaque trou) n'a appris que sur les références
décomposées de MBPP train (278 tâches) et 72 fonctions du corpus. La recherche meilleur d'abord (tuteur de l'énoncé + réseau, λ = 1)
trouve parfois un programme juste là où la référence ne se décompose pas dans les listes, ou un autre programme juste. Un **tour** :
1. **chercher** : la recherche tourne sur les tâches d'entraînement (MBPP train ; puis les tâches de la fabrique I4) à budget fixe
   (1 000 programmes), en mode « tous les verts » (elle ne s'arrête pas au premier programme qui passe les tests visibles, elle en
   garde jusqu'à 40) ;
2. **vérifier** : chaque vert passe au juge strict de C4c (≥ 200 entrées tirées, valeur comparée à celle de la référence) ; seuls les
   JUSTES restent ;
3. **démontrer** : chaque juste gardé est rejoué choix par choix dans l'environnement du marcheur ; à chaque trou on note la liste
   offerte et l'indice de l'option prise : c'est une démonstration, au même format que `demonstrations.py` ;
4. **apprendre** : le marcheur est réentraîné (même réseau, mêmes réglages que `marcheur-code-c4b-enonce-anonyme`) sur les références
   décomposées PLUS toutes les démonstrations trouvées aux tours 0..k ;
5. **mesurer** : MBPP test (499 tâches, protocole A), la même recherche à 1 000 programmes avec le réseau du tour, premier vert jugé
   par le juge strict ; HumanEval en contrôle. Le tour suivant cherche avec ce réseau.

Cas réel (MBPP train 605, « check if the given integer is a prime number ») : la recherche trouve `return num & 1` (vert, faux au juge
strict : 9 rend 1), puis plus loin un programme juste ; seul le juste devient une démonstration.

Rien de MBPP test n'entre dans l'entraînement : les démonstrations de test du fichier de C4 suite ne servent qu'à la mesure guidée
(`entrainer.partager` les met à part), les tours ne cherchent que sur train (et la fabrique) ; validation sert à régler.

Commandes (depuis `poc/`, via `./lancer.sh --fils-libres ../.venv/bin/python -m code_sachable.boucle …`) :
    collecter --tour 0 --cotes train validation --ouvriers 2
    entrainer --tour 0
    mesurer --tour 0 --cote test --ouvriers 2           (et --jeu humaneval)
    courbe
"""

from __future__ import annotations

import argparse
import gzip
import heapq
import json
import sys
import time
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parent.parent
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from code_sachable.recherche import RechercheReseau  # noqa: E402
from code_sachable.solveur import LOT  # noqa: E402

DOSSIER = RACINE_POC / "data" / "raisonnement" / "c6-boucle"
MODELES = RACINE_POC / "data" / "modeles"
DEMOS_C4B = RACINE_POC / "data" / "connaissance" / "c4b"
DEMOS_DE_BASE = [str(DEMOS_C4B / "demonstrations-mbpp-full-train+validation+prompt+test.jsonl"),
                 str(DEMOS_C4B / "demonstrations-corpus-io-train+p3-dev+p3-test.jsonl")]
MODELE_DE_BASE = "marcheur-code-c4b-enonce-anonyme"      # le réseau de la mesure « 35 justes stricts à 1 000 programmes » (C4c §1.4)
BORNES_C3 = {"instr_max": 6, "profondeur_max": 2, "etages_max": 2}
RLIMIT_DATA = 6 * 1024 ** 3


def nom_du_modele(tour: int) -> str:
    """Le réseau qui CHERCHE au tour k : celui de base au tour 0, celui appris au tour k − 1 ensuite."""
    return MODELE_DE_BASE if tour <= 0 else f"marcheur-code-c6-tour{tour - 1}"


def modele_appris(tour: int) -> str:
    return f"marcheur-code-c6-tour{tour}"


# ═══════════════════════════════ 1. la recherche « tous les verts » ═══════════════════════════════

class RechercheBoucle(RechercheReseau):
    """La recherche de `recherche.RechercheReseau` (meilleur d'abord, score log p_tuteur + λ · log p_réseau), avec :
    - `verts_max` : au-delà du premier vert, la recherche continue jusqu'au budget et garde jusqu'à `verts_max` verts (1 : elle
      s'arrête au premier, comme `RechercheReseau` — même ordre, mêmes programmes, vérifié par le test) ;
    - `rouges_gardes` : un échantillon des programmes rouges (un sur `pas_rouges` dans l'ordre d'essai), avec leurs choix, pour
      apprendre l'estimation de valeur (programme partiel → finira juste ou non) ;
    - `valeur` (pas 3) : une fonction états → log-probabilité de finir juste ; le score d'un état reçoit `mu` fois cette valeur, et un
      état sous `coupe` est jeté (la branche est coupée)."""

    def __init__(self, *a, verts_max: int = 1, rouges_gardes: int = 0, pas_rouges: int = 25, valeur=None, mu: float = 0.0,
                 coupe: float | None = None, **kw):
        super().__init__(*a, **kw)
        self.verts_max = verts_max
        self.rouges_gardes = rouges_gardes
        self.pas_rouges = pas_rouges
        self.valeur = valeur
        self.mu = mu
        self.coupe = coupe

    def _log_probs_reseau(self, spec, etats: list) -> list:
        """Comme `RechercheReseau._log_probs_reseau` ; avec une tête de valeur, le même passage donne aussi `e.log_v` pour chaque état."""
        if self.valeur is None:
            return super()._log_probs_reseau(spec, etats)
        import torch
        from code_sachable.marcheur import assembler, encoder_pas
        pol = self.politique
        pas = []
        for e in etats:
            t = e.pile[0]
            texte = getattr(e, "texte_marque", None) or self.env.rendre_partiel(e, marques=True)
            options = [[v, lp] for v, lp, _ in e.options[: self.options_reseau]]
            pas.append(encoder_pas(spec, t.sorte, t.place if t.sorte == "instr" else t.site, texte, options,
                                   pol.reseau.config.get("deja_ecrit", "tout"), pol.reseau.config.get("anonyme", False)))
        sortie = []
        with torch.no_grad():
            for k in range(0, len(pas), 128):
                lot = assembler(pas[k:k + 128], pol.appareil)
                logits, etat = passage(pol.reseau, lot)
                lp = torch.log_softmax(logits, -1).cpu().numpy()
                lv = self.valeur.log_v(etat).cpu().tolist()
                for b in range(lp.shape[0]):
                    sortie.append(lp[b, : len(pas[k + b]["opt"])].tolist())
                    etats[k + b].log_v = lv[b]
        return sortie

    def resoudre(self, tache: dict, bac, tests_filtre: list[str]) -> dict:
        from code_sachable.marcheur import Specification
        env = self.env
        t0 = time.perf_counter()
        spec = Specification(tache)
        e0 = env.commencer(tache)
        e0.bonus = 0.0
        self.ordonner(spec, [e0])
        file: list = []
        compteur = 0

        def pousser(e, k: int):
            nonlocal compteur
            if k < len(e.ordre):
                compteur += 1
                heapq.heappush(file, (-(e.logp + e.bonus + e.ordre[k][1]), compteur, e, k))

        pousser(e0, 0)
        vus, partiels = set(), set()
        lot_progs: list = []
        essayes, pops, etats_reseau, coupes = 0, 0, 0, 0
        verts: list = []
        rouges: list = []
        fini = False

        def tester() -> None:
            nonlocal essayes, fini
            del lot_progs[max(0, self.budget - essayes):]
            res = bac.tester([p for p, _ in lot_progs], tests_filtre, tache.get("setup", ""),
                             arret_au_premier_vert=self.verts_max == 1)
            for (p, e), (etat, _) in zip(lot_progs, res):
                essayes += 1
                if etat == "vert":
                    verts.append((essayes, p, e))
                    if len(verts) >= self.verts_max:
                        fini = True
                        break
                elif len(rouges) < self.rouges_gardes and essayes % self.pas_rouges == 1:
                    rouges.append((essayes, p, e))
            lot_progs.clear()

        while file and not fini and essayes + len(lot_progs) < self.budget and pops < self.pops_max \
                and time.perf_counter() - t0 < self.temps_max:
            nouveaux = []
            for _ in range(self.lot):
                if not file:
                    break
                _, _, e, k = heapq.heappop(file)
                pops += 1
                pousser(e, k + 1)
                i, c = e.ordre[k]
                n = env.suivant(e, i)
                if n is None:
                    continue
                n.logp = e.logp + c
                n.bonus = e.bonus
                n.choix = e.choix + ((e.pile[0].sorte, e.options[i][0], i + 1, len(e.options)),)
                if not n.pile:
                    prog = env.programme(n)
                    if prog is not None and prog not in vus:
                        vus.add(prog)
                        lot_progs.append((prog, n))
                    continue
                if not n.options:
                    continue
                n.texte_marque = env.rendre_partiel(n, marques=True)
                cle = (n.texte_marque, tuple((t.sorte, t.site, t.place, t.racines, t.f1, t.f2, t.profondeur) for t in n.pile)) \
                    if self.cle_avec_trous else n.texte_marque
                if cle in partiels:
                    continue
                partiels.add(cle)
                nouveaux.append(n)
            self.ordonner(spec, nouveaux)          # avec une tête de valeur, pose aussi `n.log_v` (même passage du réseau)
            if self.valeur is not None and nouveaux:
                garde = []
                for n in nouveaux:
                    if self.coupe is not None and n.log_v < self.coupe:
                        coupes += 1
                        continue
                    n.bonus = self.mu * n.log_v
                    garde.append(n)
                nouveaux = garde
            etats_reseau += len(nouveaux)
            for n in nouveaux:
                pousser(n, 0)
            if len(lot_progs) >= LOT:
                tester()
        if not fini and lot_progs and essayes < self.budget:
            tester()
        trouve = verts[0] if verts else None
        sortie = {"id": tache["id"], "resolu": trouve is not None, "essayes": trouve[0] if trouve else essayes,
                  "essayes_total": essayes, "secondes": round(time.perf_counter() - t0, 2), "pops": pops, "etats": etats_reseau,
                  "coupes": coupes,
                  "fin": "vert" if fini else ("budget" if essayes >= self.budget else "temps" if time.perf_counter() - t0
                                              >= self.temps_max else "file vide" if not file else "pops")}
        if trouve:
            sortie["programme"] = trouve[1]
            sortie["logp"] = round(trouve[2].logp, 3)
            sortie["choix"] = [list(c) for c in trouve[2].choix]
        sortie["verts"] = [{"essayes": k, "programme": p, "logp": round(e.logp, 3), "choix": [c[2] for c in e.choix]}
                           for k, p, e in verts]
        sortie["rouges"] = [{"essayes": k, "programme": p, "choix": [c[2] for c in e.choix]} for k, p, e in rouges]
        return sortie


# ═══════════════════════════════ 2. rejouer un programme trouvé : la démonstration ═══════════════════════════════

def rejouer(env, tache: dict, rangs: list[int], avec_options: bool = True) -> list[dict] | None:
    """Les pas d'un programme trouvé par la recherche : `rangs` = le rang (1 = premier) de l'option prise à chaque trou, dans la liste
    complète de l'environnement (`e.options`). Rend [{"sorte", "site", "texte", "options", "cible"}] (format de `demonstrations.py`),
    ou None si le rejeu ne mène pas au même programme (listes changées entre-temps)."""
    e = env.commencer(tache)
    pas = []
    for r in rangs:
        if not e.pile or r - 1 >= len(e.options):
            return None
        t = e.pile[0]
        p = {"sorte": t.sorte, "site": t.place if t.sorte == "instr" else t.site, "cible": r - 1,
             "texte": env.rendre_partiel(e, marques=True)}
        if avec_options:
            p["options"] = [[v, round(lp, 4)] for v, lp, _ in e.options]
        pas.append(p)
        e = env.suivant(e, r - 1)
        if e is None:
            return None
    if e.pile:
        return None
    return pas


# ═══════════════════════════════ 3. les tâches ═══════════════════════════════

def taches_mbpp(jeu: str, cote: str, limite: int | None = None) -> list[dict]:
    from code_sachable.recherche import _taches
    return _taches(jeu, cote, limite)


FABRIQUE = RACINE_POC / "data" / "raisonnement" / "i4-fabrique"
TRANCHES = DOSSIER / "fabrique-tranches.jsonl.gz"


def _lignes_gz(chemin: Path) -> list[dict]:
    """Les lignes complètes d'un fichier `.jsonl.gz` (un fichier encore en cours d'écriture par la fabrique s'arrête avant la fin)."""
    sortie = []
    try:
        with gzip.open(chemin, "rt", encoding="utf-8") as f:
            for l in f:
                try:
                    sortie.append(json.loads(l))
                except json.JSONDecodeError:
                    break
    except (EOFError, OSError):
        pass
    return sortie


def difficulte(code: str, entree: str) -> int:
    """La difficulté d'une tâche : le nombre de nœuds `ast` du corps de sa fonction de référence (MBPP 141 `return sorted(nums)` : 5 ;
    une boucle avec un `if` : 30 et plus)."""
    import ast
    try:
        arbre = ast.parse(code)
    except (SyntaxError, ValueError, RecursionError):
        return 10 ** 6
    for n in ast.walk(arbre):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == entree:
            return sum(1 for st in n.body for _ in ast.walk(st))
    return 10 ** 6


def preparer_tranches(taille: int = 500) -> dict:
    """Réunit les tâches de la fabrique I4 déjà écrites (`taches-*.jsonl.gz` et leur `oracle-*.jsonl.gz`), écarte toute tâche qui
    viendrait de MBPP hors du côté train (garde contre la fuite : une variante de MBPP n'est acceptée que si sa tâche d'origine est de
    MBPP train), les range de la plus facile à la plus dure (`difficulte`), et les découpe en tranches de `taille` : `TRANCHES`."""
    from code_sachable.taches import lire
    cotes_mbpp = {t["id"]: t["cote"] for t in lire("mbpp-full")}
    taches, ecartees = [], {"origine hors de MBPP train": 0, "sans oracle": 0, "oracle non déterministe ou court": 0, "doublon": 0}
    vus = set()
    for f in sorted(FABRIQUE.glob("taches-*.jsonl.gz")):
        oracles = {o["id"]: o for o in _lignes_gz(FABRIQUE / f.name.replace("taches-", "oracle-"))}
        for x in _lignes_gz(f):
            o = x.get("origine")
            if (o and cotes_mbpp.get(o) != "train") or x.get("cote") != "train" or x["id"].startswith(("mbpp/", "HumanEval")):
                ecartees["origine hors de MBPP train"] += 1
                continue
            if x["id"] in vus:
                ecartees["doublon"] += 1
                continue
            table = oracles.get(x["id"])
            if table is None:
                ecartees["sans oracle"] += 1
                continue
            if table.get("non_deterministe") or len(table.get("appels") or []) < 3:
                ecartees["oracle non déterministe ou court"] += 1
                continue
            t = adapter_fabrique(x)
            if t is None:
                continue
            vus.add(x["id"])
            t["oracle"] = {k: table[k] for k in ("id", "appels", "niveaux", "valeurs", "non_deterministe")}
            # la difficulté : la profondeur mesurée par la fabrique (nombre de choix de la référence dans les listes, N = ∞) ; une
            # référence qui ne s'exprime pas dans les listes passe à la fin
            t["difficulte"] = x["profondeur"] if x.get("profondeur") is not None else 10 ** 6
            t["fichier"] = f.name
            taches.append(t)
    taches.sort(key=lambda t: (t["difficulte"], t["id"]))
    DOSSIER.mkdir(parents=True, exist_ok=True)
    with gzip.open(TRANCHES, "wt", encoding="utf-8") as g:
        for k, t in enumerate(taches):
            t["tranche"] = k // taille
            g.write(json.dumps(t, ensure_ascii=False) + "\n")
    from collections import Counter
    b = {"tâches": len(taches), "écartées": ecartees, "par jeu": dict(Counter(t["jeu"] for t in taches)),
         "tranches": {k: {"tâches": n, "difficulté min–max": [min(t["difficulte"] for t in taches if t["tranche"] == k),
                                                               max(t["difficulte"] for t in taches if t["tranche"] == k)]}
                      for k, n in sorted(Counter(t["tranche"] for t in taches).items())}}
    (DOSSIER / "fabrique-tranches.bilan.json").write_text(json.dumps(b, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(b, ensure_ascii=False), flush=True)
    return b


def taches_fabrique(tranches: list[int], limite: int | None = None) -> list[dict]:
    """Les tâches de la fabrique I4 des tranches demandées (`preparer_tranches`), avec leur table d'oracle (`oracle`)."""
    voulues = set(tranches)
    sortie = [t for t in _lignes_gz(TRANCHES) if t["tranche"] in voulues]
    return sortie[:limite] if limite else sortie


def adapter_fabrique(x: dict) -> dict | None:
    """Une ligne de la fabrique → une tâche de la boucle (protocole A : les tests visibles filtrent ; la table d'oracle juge)."""
    if not x.get("tests") or not x.get("code") or not x.get("entree"):
        return None
    t = dict(x)
    t.setdefault("jeu", "fabrique")
    t["cote"] = "train"
    t.setdefault("enonce", "")
    t.setdefault("setup", "")
    t.setdefault("tests_caches", [])
    t.setdefault("types_parametres", [])
    t.setdefault("types_elements", [])
    if "litteraux" not in t:
        from code_sachable.taches import litteraux_et_types
        lit, _, _ = litteraux_et_types(t["tests"], t["entree"], t["enonce"])
        t["litteraux"] = [repr(v) for v in lit]
    return t


# ═══════════════════════════════ 4. l'ouvrier : chercher, juger, démontrer ═══════════════════════════════

def _environnement_et_tuteurs(appris: bool = False):
    """Le tuteur de l'énoncé et l'environnement du marcheur (bornes de C3). `appris` : les 88 fonctions apprises d'I3
    (`abstractions.ListesAppris`, extraites du côté entraînement seulement) entrent dans les listes de gabarits comme options
    `appris:<nom>` ; choisir l'une écrit `<nom>(⟨?⟩, …)` (MBPP 132 : `appris_…(p0)` = `''.join(p0)`), et le programme rendu commence
    par les définitions qu'il emploie — même branchement que `abstractions.solveur_appris`, appliqué à l'environnement du marcheur."""
    from code_sachable.enonce import environnement_enonce, tuteurs_enonce
    T = tuteurs_enonce()
    if not appris:
        return T, environnement_enonce(T, **BORNES_C3)
    from code_sachable.abstractions import SORTIE as SORTIE_I3, ListesAppris
    from code_sachable.solveur import Trou
    donnees = json.loads((SORTIE_I3 / "appris.json").read_text(encoding="utf-8"))
    TA = ListesAppris(T, donnees)
    env = environnement_enonce(TA, **BORNES_C3)
    fonctions = {f.nom: f for f in TA.fonctions}

    class EnvironnementAppris(type(env)):
        def _constructible(self, g, profondeur):
            if isinstance(g, str) and g.startswith("appris:"):
                return profondeur < 2
            return super()._constructible(g, profondeur)

        def _modele(self, valeur, site, profondeur):
            if isinstance(valeur, str) and valeur.startswith("appris:"):
                f = fonctions[valeur[len("appris:"):]]
                n = f.d["parametres"]
                sites = f.d.get("sites_parametres") or ["Call.args"] * n
                trous = tuple(Trou("expr", i + 1, site=sites[i], profondeur=profondeur + 1) for i in range(n))
                return (f"{f.nom}(" + ", ".join(f"__h{i + 1}__" for i in range(n)) + ")", trous, n, 0)
            return super()._modele(valeur, site, profondeur)

        def rendre(self, e):
            prog = super().rendre(e)
            emplois = [f for nom, f in fonctions.items() if nom + "(" in prog]
            if not emplois:
                return prog
            imports = sorted({i for f in emplois for i in f.d["imports"]})
            return "".join(i + "\n" for i in imports) + "".join(f.d["source"] for f in emplois) + prog

    env.__class__ = EnvironnementAppris
    return TA, env


def _base_des_tuteurs(T):
    """Le tuteur de l'énoncé sous l'enveloppe des fonctions apprises (ses comptes du domaine se changent sur lui)."""
    return getattr(T, "_b", T)


def tache_de_recherche(t: dict) -> tuple[dict, str | None]:
    """La tâche telle que la recherche la voit, et la tâche de MBPP train retirée des comptes du tuteur. Une tâche de MBPP train n'est
    jamais comptée pour elle-même ; une variante de la fabrique (MBPP 602 avec d'autres tests) ne compte pas non plus sa tâche
    d'origine : la recherche la voit sous l'identifiant de l'origine (le tuteur de l'énoncé retire alors le document de l'origine)."""
    if t["jeu"] == "mbpp-full" and t["cote"] == "train":
        return t, t["id"]
    if t.get("origine"):
        return dict(t, id=t["origine"]), t["origine"]
    return t, None


def _ouvrier(rang: int, ouvriers: int, a: dict, chemins: dict) -> None:
    import resource
    resource.setrlimit(resource.RLIMIT_DATA, (RLIMIT_DATA, RLIMIT_DATA))
    import torch
    from code_sachable.bac import Bac
    from code_sachable.demonstrations import specification
    from code_sachable.entrainer import appareil, charger, juger_reponse
    from code_sachable.juge_strict import juger_strict, lire_oracle, table_oracle
    from code_sachable.listes import ComptesDomaine
    from code_sachable.marcheur import Politique
    from code_sachable.taches import lire
    torch.set_num_threads(2)
    T, env = _environnement_et_tuteurs(a.get("appris", False))
    pol = None
    if a["modele"] and a["lam"] > 0:
        dev = appareil()
        pol = Politique(charger(a["modele"], dev), dev)
    valeur = None
    if a.get("valeur"):
        valeur = EstimateurDeValeur.charger(a["valeur"], pol.appareil if pol else torch.device("cpu"))
    moteur = RechercheBoucle(env, pol, a["lam"], a["budget"], a["temps"], verts_max=a["verts_max"],
                             rouges_gardes=a.get("rouges", 0), valeur=valeur, mu=a.get("mu", 0.0), coupe=a.get("coupe"))
    if a.get("i2"):
        # la recherche dirigée par les valeurs d'I2 (sans réseau ; I1 branché : ses k premières propositions exactes essayées d'abord) ;
        # elle s'arrête au premier vert ; un vert juste est ensuite décomposé dans les listes du marcheur (`demonstrations.decomposer`)
        from code_sachable.recherche_valeurs import solveur_valeurs
        moteur = solveur_valeurs(_base_des_tuteurs(T), a["budget"], a["temps"], effets=a.get("effets", 3))
    taches = charger_taches(a)
    critique = charger_critique() if any(t["jeu"] == "i4-corpus" for t in taches) else None
    oracles = {}
    for jeu in {t["jeu"] for t in taches}:
        if jeu in ("mbpp-full", "humaneval"):
            oracles.update(lire_oracle(jeu))
    codes_train = [(t["id"], t["code"]) for t in lire("mbpp-full") if t["cote"] == "train"]
    exclue = "∅"
    with Bac(delai=0.5) as bac, open(chemins["resultats"], "w", encoding="utf-8") as fr, \
            open(chemins["demos"], "w", encoding="utf-8") as fd:
        for k, t in enumerate(taches):
            if k % ouvriers != rang:
                continue
            # une tâche de MBPP train n'est jamais comptée pour elle-même (comptes du domaine refaits sans sa référence ; le tuteur de
            # l'énoncé retire déjà son document)
            tr, voulue = tache_de_recherche(t)
            if voulue != exclue or t["jeu"] != "mbpp-full":
                # comptes refaits sans la tâche (ou sans l'origine d'une variante) ; listes vidées (une variante a les mêmes mots que
                # son origine mais d'autres littéraux)
                if voulue != exclue:
                    _base_des_tuteurs(T).domaine = ComptesDomaine([c for i, c in codes_train if i != voulue])
                _base_des_tuteurs(T)._cache.clear()
                T._cache.clear()
                env._listes.clear()
                exclue = voulue
            try:
                try:
                    r = moteur.resoudre(tr, bac, t["tests"])
                except MemoryError:
                    # la borne RLIMIT_DATA (6 Go) atteinte après ~260 tâches par les caches des tuteurs (mesure du tour 0 : 12 tâches
                    # de MBPP test perdues) : caches vidés (sans effet sur les listes, qui sont recalculées), puis un second essai
                    import gc
                    _base_des_tuteurs(T)._cache.clear()
                    T._cache.clear()
                    env._listes.clear()
                    getattr(env, "_parse", {}).clear()
                    gc.collect()
                    r = moteur.resoudre(tr, bac, t["tests"])
            except Exception as x:  # noqa: BLE001 — une erreur du moteur sur une tâche n'arrête pas l'ouvrier
                r = {"id": t["id"], "resolu": False, "essayes": 0, "erreur": f"{type(x).__name__}: {x}"[:200], "verts": [],
                     "rouges": []}
            r["id"] = t["id"]
            r["jeu"], r["cote"], r["tranche"] = t["jeu"], t["cote"], t.get("tranche")
            if a.get("i2"):
                r["verts"] = [{"essayes": r["essayes"], "programme": r["programme"], "logp": r.get("logp", 0.0), "choix": None}] \
                    if r.get("resolu") else []
                r["rouges"] = []
                r.pop("choix", None)
            table = oracles.get(t["id"]) or t.get("oracle")
            if r["verts"] and table is None:
                table = table_oracle(t, bac)
            for v in r["verts"]:
                j = juger_strict(t, v["programme"], bac, table)
                v["verdict"] = j["verdict"]
                v["juste_strict"] = j["juste_strict"]
                v["différences"] = j["différences"]
            if r["resolu"]:
                r["juste_strict"] = r["verts"][0]["juste_strict"]
                r["verdict_strict"] = r["verts"][0]["verdict"]
                if a.get("juge_ancien"):
                    r.update(juger_reponse(t, r["programme"], bac))
            # les démonstrations : les justes les plus courts (au plus `demos_max` par tâche, au plus 2 choix de plus que le plus
            # court : MBPP 899, `return True` (4 choix) est gardé, `if arr == arr: return True` (9 choix) ne l'est pas)
            n_demos = 0
            if a.get("demontrer") and t["cote"] == "train":        # jamais de démonstration hors du côté train
                justes = sorted((v for v in r["verts"] if v["juste_strict"]), key=lambda v: (len(v["choix"] or []), v["essayes"]))
                for v in justes:
                    if n_demos >= a["demos_max"] or len(v["choix"] or []) > len(justes[0]["choix"] or []) + 2:
                        break
                    if t["jeu"] == "i4-corpus" and critique is not None:
                        # réserve de la fabrique : le domaine tiré d'une fonction du corpus est parfois trop étroit (`return v * 1000`
                        # juste parce que seuls des entiers ont été tirés) ; le critique de C4c (sans la référence) doit y croire
                        v["critique"] = round(probabilite_du_critique(critique, t, v, r["verts"], bac), 3)
                        if v["critique"] < SEUIL_CRITIQUE:
                            continue
                    if v["choix"] is None:                       # trouvé par I2 : décomposé dans les listes du marcheur
                        from code_sachable.demonstrations import decomposer
                        try:
                            d = decomposer(env, dict(tr, code=v["programme"]))
                        except (RecursionError, SyntaxError, ValueError, KeyError) as x:
                            d = {"ok": False, "raison": f"{type(x).__name__}"}
                        pas = d["pas"] if d.get("ok") else None
                        v["decomposition"] = "ok" if pas else (d.get("raison") or "")[:80]
                    else:
                        pas = rejouer(env, tr, v["choix"])
                    if pas is None:
                        v["rejeu"] = "raté"
                        continue
                    fd.write(json.dumps({**specification(t), "ok": True, "raison": "", "pas": pas, "programme": v["programme"],
                                         "source": f"c6-tour{a['tour']}", "essayes": v["essayes"], "origine": t.get("origine") or t["id"]},
                                        ensure_ascii=False) + "\n")
                    n_demos += 1
                fd.flush()
            r["demonstrations"] = n_demos
            fr.write(json.dumps(r, ensure_ascii=False) + "\n")
            fr.flush()


SEUIL_CRITIQUE = 0.5


def charger_critique():
    """Le critique de C4c (`data/connaissance/c4c/critique.json`, régression logistique sur 16 traits lus sans la référence)."""
    import numpy as np
    from code_sachable.critique import Critique
    from code_sachable.juge_strict import DONNEES as DONNEES_C4C
    e = json.loads((DONNEES_C4C / "critique.json").read_text(encoding="utf-8"))
    c = Critique(e["l2"])
    c.w, c.mu, c.sd = np.array(e["w"]), np.array(e["mu"]), np.array(e["sd"])
    return c


def probabilite_du_critique(critique, tache: dict, vert: dict, verts: list[dict], bac) -> float:
    """La probabilité, selon le critique, que `vert` soit juste, lue parmi les verts de la tâche (au plus 8, le vert compris)."""
    import math
    from code_sachable.critique import comportements, traits
    autres = [v for v in verts if v is not vert][:7]
    groupe = [vert] + autres
    niveaux, empreintes, sortes = comportements(tache, groupe, bac)
    X = traits(tache, groupe, niveaux, empreintes, sortes, list(range(len(groupe))))
    return 1.0 / (1.0 + math.exp(-float(critique.score(X[:1])[0])))


def charger_taches(a: dict) -> list[dict]:
    taches = []
    for cote in a.get("cotes") or []:
        taches += taches_mbpp(a["jeu"], cote, a.get("limite"))
    if a.get("fabrique"):
        fab = taches_fabrique(a["fabrique"])
        if a.get("jeux_fabrique"):
            fab = [t for t in fab if t["jeu"] in a["jeux_fabrique"]]
        # au plus `par_origine` variantes d'une même tâche de MBPP train (la fabrique en fait ~22 par tâche, au même énoncé et à la même
        # référence) ; puis une tâche sur `pas_fabrique` (tirage régulier dans l'ordre de difficulté)
        vues: dict = {}
        garde = []
        for t in fab:
            o = t.get("origine")
            if o:
                vues[o] = vues.get(o, 0) + 1
                if vues[o] > a.get("par_origine", 2):
                    continue
            garde.append(t)
        taches += garde[a.get("debut_fabrique", 0):: a.get("pas_fabrique", 1)][: a.get("limite_fabrique")]
    if a.get("ids"):
        garder = set(a["ids"])
        taches = [t for t in taches if t["id"] in garder]
    if a.get("part"):
        # « k/n » : la k-ième tranche sur n (tâches k, k + n, …), pour mesurer en morceaux dans des processus séparés ; `sauf` : les
        # tâches déjà présentes dans un fichier de résultats (une mesure arrêtée, reprise ailleurs)
        k, n = (int(x) for x in a["part"].split("/"))
        taches = taches[k::n]
    if a.get("sauf"):
        faites = {json.loads(l)["id"] for f in a["sauf"] for l in open(f, encoding="utf-8")
                  if "erreur" not in json.loads(l)}
        taches = [t for t in taches if t["id"] not in faites]
    if a.get("sauf_resolues"):
        # les tâches déjà résolues (au moins un juste) aux tours d'avant ne sont pas recherchées de nouveau : leurs démonstrations
        # restent dans l'entraînement
        resolues = taches_resolues(a["tour"])
        taches = [t for t in taches if t["id"] not in resolues]
    return taches


def taches_resolues(avant_le_tour: int) -> set[str]:
    """Les tâches d'entraînement où une collecte des tours 0..k−1 a trouvé au moins un programme juste au juge strict."""
    sortie = set()
    for k in range(avant_le_tour):
        for f in (DOSSIER / f"tour{k}").glob("collecte*.resultats.jsonl"):
            for l in f.open(encoding="utf-8"):
                r = json.loads(l)
                if any(v.get("juste_strict") for v in r.get("verts") or []):
                    sortie.add(r["id"])
    return sortie


def lancer(a: dict, nom: str) -> dict:
    """Lance `a["ouvriers"]` ouvriers sur les tâches, réunit `<nom>.resultats.jsonl` et `<nom>.demos.jsonl` dans le dossier du tour."""
    import multiprocessing as mp
    dossier = DOSSIER / f"tour{a['tour']}"
    dossier.mkdir(parents=True, exist_ok=True)
    ctx = mp.get_context("spawn")
    parts = [{"resultats": str(dossier / f"{nom}.resultats.part{r}.jsonl"), "demos": str(dossier / f"{nom}.demos.part{r}.jsonl")}
             for r in range(a["ouvriers"])]
    t0 = time.perf_counter()
    procs = [ctx.Process(target=_ouvrier, args=(r, a["ouvriers"], a, c)) for r, c in enumerate(parts)]
    for p in procs:
        p.start()
    for p in procs:
        p.join()
    for cle in ("resultats", "demos"):
        lignes = sorted((json.loads(l) for c in parts for l in open(c[cle], encoding="utf-8")), key=lambda x: x["id"])
        with (dossier / f"{nom}.{cle}.jsonl").open("w", encoding="utf-8") as f:
            for x in lignes:
                f.write(json.dumps(x, ensure_ascii=False) + "\n")
        for c in parts:
            Path(c[cle]).unlink()
    resultats = [json.loads(l) for l in (dossier / f"{nom}.resultats.jsonl").open(encoding="utf-8")]
    b = bilan(resultats)
    b.update(réglage={k: a.get(k) for k in ("tour", "modele", "lam", "budget", "temps", "verts_max", "jeu", "cotes", "valeur", "mu",
                                            "coupe", "appris", "fabrique", "jeux_fabrique", "par_origine", "sauf_resolues", "i2", "effets")},
             secondes_au_mur=round(time.perf_counter() - t0))
    (dossier / f"{nom}.bilan.json").write_text(json.dumps(b, ensure_ascii=False, indent=1), encoding="utf-8")
    print(nom, json.dumps({k: v for k, v in b.items() if k not in ("justes", "justes à la lecture")}, ensure_ascii=False), flush=True)
    return b


BUDGETS = (10, 100, 1000, 10_000)


def bilan(resultats: list[dict]) -> dict:
    """Par budget : tâches avec un vert, premier vert juste au juge strict, au moins un vert juste (plafond) ; démonstrations."""
    from collections import Counter
    from code_sachable.juge_strict import juste_a_la_lecture

    def premier_juste_lecture(r):
        return juste_a_la_lecture({"id": r["id"], "vert": True, "juste_strict": r.get("juste_strict"),
                                   "programme": r.get("programme")})

    verts = [r for r in resultats if r.get("resolu")]
    par_jeu = Counter(f"{r.get('jeu')}/{r.get('cote')}" for r in resultats)
    return {"tâches": len(resultats), "par jeu": dict(par_jeu),
            "verts par budget": {b: sum(1 for r in verts if r["essayes"] <= b) for b in BUDGETS},
            "premier vert juste strict par budget": {b: sum(1 for r in verts if r.get("juste_strict") and r["essayes"] <= b)
                                                     for b in BUDGETS},
            "premier vert juste, juge ancien, par budget": {b: sum(1 for r in verts if r.get("juste") and r["essayes"] <= b)
                                                            for b in BUDGETS},
            "strict corrigé par la lecture par budget": {b: sum(1 for r in verts if premier_juste_lecture(r) and r["essayes"] <= b)
                                                         for b in BUDGETS},
            "au moins un vert juste (plafond)": sum(1 for r in resultats if any(v.get("juste_strict") for v in r.get("verts") or [])),
            "verts": sum(len(r.get("verts") or []) for r in resultats),
            "verts justes": sum(sum(1 for v in r.get("verts") or [] if v.get("juste_strict")) for r in resultats),
            "démonstrations": sum(r.get("demonstrations", 0) for r in resultats),
            "fins": dict(Counter(r.get("fin", "?") for r in resultats)),
            "erreurs": sum(1 for r in resultats if "erreur" in r),
            "secondes (total)": round(sum(r.get("secondes", 0) for r in resultats)),
            "justes": sorted(r["id"] for r in verts if r.get("juste_strict")),
            "justes à la lecture": sorted(r["id"] for r in verts if premier_juste_lecture(r))}


# ═══════════════════════════════ 5. l'apprentissage ═══════════════════════════════

# ═══════════════════════════════ 5 bis. les références connues, décomposées directement (décision de l'utilisateur, 20 h 45) ═══════════

REFERENCES = DOSSIER / "references"
TACHES_CORPUS_COURT = RACINE_POC / "data" / "connaissance" / "c4" / "taches-corpus-court.jsonl"


def taches_a_reference(jeu: str) -> list[dict]:
    """Les tâches dont la référence est connue, hors MBPP (déjà décomposé par C4 suite) : « fabrique » = les 3 056 fonctions du corpus de
    la fabrique I4 (avec tests visibles et table d'oracle) ; « corpus-court » = les 12 000 fonctions courtes du corpus de C4 (sans tests).
    Les 8 420 variantes de MBPP train ne sont PAS reprises : elles ont le programme de leur tâche d'origine, déjà décomposé une fois."""
    if jeu == "fabrique":
        return [t for t in _lignes_gz(TRANCHES) if t["jeu"] == "i4-corpus"]
    return [json.loads(l) for l in TACHES_CORPUS_COURT.open(encoding="utf-8")]


def decomposer_references(jeu: str, part: str | None = None) -> dict:
    """Décompose chaque référence en démonstration (`demonstrations.decomposer`, dans l'environnement du marcheur et les listes du
    tuteur de l'énoncé — les mêmes que pour MBPP en C4 suite, bornes larges : 16 instructions, 4 blocs) ; une tâche de la fabrique n'est
    gardée que si le programme rejoué passe ses tests visibles dans le bac. Écrit `references/demonstrations-<jeu>[.partk].jsonl`.
    Pas de filtre du domaine étroit (réserve de la fabrique : `return v * 1000`) : en imitation la référence reste un vrai programme."""
    from collections import Counter
    from code_sachable.bac import Bac
    from code_sachable.demonstrations import decomposer, specification
    from code_sachable.enonce import environnement_enonce, tuteurs_enonce
    T = tuteurs_enonce()
    env = environnement_enonce(T)
    taches = taches_a_reference(jeu)
    nom = f"demonstrations-{jeu}"
    if part:
        k, n = (int(x) for x in part.split("/"))
        taches = taches[k::n]
        nom += f".part{k}"
    REFERENCES.mkdir(parents=True, exist_ok=True)
    raisons: Counter = Counter()
    t0 = time.perf_counter()
    ok = 0
    vus = set()
    with Bac(delai=1.0) as bac, (REFERENCES / f"{nom}.jsonl").open("w", encoding="utf-8") as f:
        for t in taches:
            if t["code"] in vus:                       # un même programme ne compte qu'une fois
                raisons["programme déjà vu"] += 1
                continue
            vus.add(t["code"])
            try:
                d = decomposer(env, t)
            except (RecursionError, SyntaxError, ValueError, KeyError, IndexError) as x:
                d = {"ok": False, "raison": type(x).__name__, "pas": []}
            if d["ok"] and t.get("tests"):
                (etat, _), = bac.tester([d["programme"]], t["tests"], t.get("setup", ""))
                if etat != "vert":
                    d["ok"] = False
                    d["raison"] = "rouge aux tests"
            if not d["ok"]:
                raisons[(d.get("raison") or "?").split(" :")[0]] += 1
                continue
            ok += 1
            f.write(json.dumps({**specification(t), "ok": True, "raison": "", "pas": d["pas"], "programme": d["programme"],
                                "source": f"référence-{jeu}", "origine": t["id"]}, ensure_ascii=False) + "\n")
    b = {"jeu": jeu, "tâches": len(taches), "décomposées": ok, "échecs": dict(raisons.most_common()),
         "secondes": round(time.perf_counter() - t0)}
    (REFERENCES / f"{nom}.bilan.json").write_text(json.dumps(b, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(b, ensure_ascii=False), flush=True)
    return b


def demos_des_references() -> list[str]:
    return [str(f) for f in sorted(REFERENCES.glob("demonstrations-*.jsonl"))]


def demos_des_tours(jusqu_a: int) -> list[str]:
    """Les fichiers de démonstrations trouvées aux tours 0..k (côté train seulement : `entrainer.partager` met MBPP validation au dev
    et MBPP test à part ; la boucle ne cherche jamais sur test)."""
    sortie = []
    for k in range(jusqu_a + 1):
        for f in sorted((DOSSIER / f"tour{k}").glob("collecte*.demos.jsonl")):
            sortie.append(str(f))
    return sortie


def verifier_sans_fuite(fichiers: list[str]) -> int:
    """Aucune démonstration trouvée par la boucle ne vient de MBPP test ni de validation (lève sinon) ; rend leur nombre."""
    n = 0
    for f in fichiers:
        for l in open(f, encoding="utf-8"):
            d = json.loads(l)
            if d["jeu"].startswith("mbpp") and d["cote"] != "train":
                raise ValueError(f"fuite : {d['id']} ({d['cote']}) dans {f}")
            if d["jeu"] == "humaneval":
                raise ValueError(f"fuite : {d['id']} dans {f}")
            n += 1
    return n


PAR_ORIGINE_DEMOS = 2


def entrainer_tour(tour: int, epoques: int = 30, avec_references: bool = False, nom: str | None = None,
                   mbpp_seul: bool = False) -> str:
    """Réentraîne le marcheur (de zéro, même graine et mêmes réglages que le réseau de base) sur les références décomposées et les
    démonstrations des tours 0..k ; écrit `data/modeles/marcheur-code-c6-tour<k>.pt`."""
    from code_sachable.entrainer import imiter
    trouvees = demos_des_tours(tour)
    n = verifier_sans_fuite(trouvees)
    # une variante de la fabrique garde le programme de sa tâche d'origine : au plus `PAR_ORIGINE_DEMOS` démonstrations par tâche
    # d'origine (MBPP 602 et ses 25 variantes comptent pour une), les plus courtes d'abord
    groupes: dict = {}
    for f in trouvees:
        for l in open(f, encoding="utf-8"):
            d = json.loads(l)
            if mbpp_seul and d["jeu"] not in ("mbpp-full", "i4-mbpp-variante"):
                continue                     # `mbpp_seul` : seulement ce que la boucle a trouvé sur MBPP train et ses variantes
            groupes.setdefault(d.get("origine") or d["id"], []).append(d)
    filtre = DOSSIER / f"tour{tour}" / ("demos-dedoublonnees-mbpp.jsonl" if mbpp_seul else "demos-dedoublonnees.jsonl")
    gardees = 0
    with filtre.open("w", encoding="utf-8") as g:
        for cle in sorted(groupes):
            vus = set()
            for d in sorted(groupes[cle], key=lambda d: (len(d["pas"]), d["id"])):
                if d["programme"] in vus or len(vus) >= PAR_ORIGINE_DEMOS:
                    continue
                vus.add(d["programme"])
                g.write(json.dumps(d, ensure_ascii=False) + "\n")
                gardees += 1
    print(f"tour {tour} : {n} démonstrations trouvées par la boucle ({len(trouvees)} fichiers), {gardees} gardées sur "
          f"{len(groupes)} tâches d'origine", flush=True)
    trouvees = [str(filtre)] + (demos_des_references() if avec_references else [])
    nom = nom or modele_appris(tour)
    args = argparse.Namespace(nom=nom, demos=DEMOS_DE_BASE + trouvees, d=160, couches=4, epoques=epoques, lot=32, lr=5e-4, graine=0,
                              sans_tuteur=False, deja_ecrit="locaux", anonyme=True)
    imiter(args)
    return nom


def affiner(tour: int, depart: str, nom: str, epoques: int = 10, lr: float = 1e-4) -> str:
    """Pré-entraîné puis affiné : part du réseau `depart` (entraîné sur toutes les références, corpus compris) et le réentraîne
    `epoques` passages, à un pas d'apprentissage 5 fois plus petit, sur les seules démonstrations au style de MBPP : les références de
    MBPP train décomposées par C4 suite, les 72 du jeu du corpus de C2, et les démonstrations de la boucle trouvées sur MBPP train et ses
    variantes (tours 0..k, dédoublonnées par tâche d'origine). Pourquoi : les 3 535 fonctions du corpus ajoutées font baisser le choix
    guidé sur MBPP validation (53,9 → 52,1 %, comme en C4 : le corpus n'écrit pas comme MBPP)."""
    import code_sachable.entrainer as E
    from code_sachable.entrainer import appareil, charger
    trouvees = demos_des_tours(tour)
    verifier_sans_fuite(trouvees)
    filtre = DOSSIER / f"tour{tour}" / "demos-mbpp-affinage.jsonl"
    groupes: dict = {}
    for f in trouvees:
        for l in open(f, encoding="utf-8"):
            d = json.loads(l)
            if d["jeu"] in ("mbpp-full", "i4-mbpp-variante"):
                groupes.setdefault(d.get("origine") or d["id"], []).append(d)
    with filtre.open("w", encoding="utf-8") as g:
        for cle in sorted(groupes):
            vus = set()
            for d in sorted(groupes[cle], key=lambda d: (len(d["pas"]), d["id"])):
                if d["programme"] in vus or len(vus) >= PAR_ORIGINE_DEMOS:
                    continue
                vus.add(d["programme"])
                g.write(json.dumps(d, ensure_ascii=False) + "\n")
    dev = appareil()
    init = charger(depart, dev)
    init.train()
    ancien = E.Marcheur
    E.Marcheur = lambda **kw: init               # `imiter` construit son réseau par `Marcheur(...)` : il reçoit celui de départ
    try:
        E.imiter(argparse.Namespace(nom=nom, demos=DEMOS_DE_BASE + [str(filtre)], d=160, couches=4, epoques=epoques, lot=32, lr=lr,
                                    graine=0, sans_tuteur=False, deja_ecrit="locaux", anonyme=True))
    finally:
        E.Marcheur = ancien
    return nom


# ═══════════════════════════════ 6. la courbe ═══════════════════════════════

def courbe() -> list[dict]:
    """Les mesures de chaque tour (MBPP test, HumanEval) et de la recherche sans boucle, en une table."""
    lignes = []
    for f in sorted(DOSSIER.glob("tour*/mesure-*.bilan.json")):
        b = json.loads(f.read_text(encoding="utf-8"))
        lignes.append({"fichier": f"{f.parent.name}/{f.name}", "tâches": b["tâches"], "verts": b["verts par budget"],
                       "strict": b["premier vert juste strict par budget"], "lecture": b["strict corrigé par la lecture par budget"],
                       "ancien": b["premier vert juste, juge ancien, par budget"]})
    (DOSSIER / "courbe.json").write_text(json.dumps(lignes, ensure_ascii=False, indent=1), encoding="utf-8")
    for x in lignes:
        print(json.dumps(x, ensure_ascii=False))
    return lignes


# ═══════════════════════════════ 7. l'estimation de valeur (pas 3) ═══════════════════════════════

#
# Ce qu'elle estime : pour un programme partiel (MBPP 12 : `return sorted(M, key=⟨?⟩)`), la probabilité qu'un programme complet qui en
# descend, parmi ceux que la recherche essaierait, soit juste au juge strict. Les données : les programmes essayés pendant la collecte
# d'un tour — tous les verts (jugés : juste 1, faux 0) et un rouge sur 25 (0), chacun rejoué choix par choix ; chaque préfixe reçoit la
# moyenne pondérée des issues des programmes qui en descendent (un rouge gardé pèse pour les ~25 rouges qu'il représente). Le réseau :
# l'encodeur du marcheur qui cherche, GELÉ (le même passage que pour ranger les options), et une petite tête (2d → d → 1) sur le jeton
# <cls> et le jeton du trou courant. Dans la recherche : le score d'un état reçoit μ · log v (v = la valeur estimée) ; un état dont
# log v est sous la coupe est jeté.

def encoder_contexte(reseau, ctx, sorte):
    """La première moitié de `Marcheur.forward` : rend (h [B, L, d], état [B, 2d] = <cls> et moyenne des jetons du trou courant)."""
    import torch
    from code_sachable.marcheur import PAD, _SPECIAUX
    L = ctx.shape[1]
    pos = torch.arange(L, device=ctx.device)[None]
    x = reseau.plongement(ctx) + reseau.position(pos)
    x[:, 0] = x[:, 0] + reseau.sorte(sorte)
    pad = ctx == PAD
    h = reseau.n_ctx(reseau.encodeur(x, src_key_padding_mask=pad))
    trou = (ctx == _SPECIAUX["⟨?⟩"]).float()
    trou = trou / trou.sum(1, keepdim=True).clamp(min=1)
    return h, torch.cat([h[:, 0], torch.einsum("bl,bld->bd", trou, h)], -1)


def passage(reseau, lot: dict):
    """`Marcheur.forward` (mêmes logits ; vérifié par le test) qui rend aussi l'état [B, 2d] lu par la tête de valeur."""
    import torch
    from code_sachable.marcheur import PAD
    ctx, opt, traits, masque, sorte = lot["ctx"], lot["opt"], lot["traits"], lot["masque"], lot["sorte"]
    if not reseau.avec_tuteur:
        traits = torch.cat([torch.zeros_like(traits[..., :4]), traits[..., 4:]], -1)
    h, etat = encoder_contexte(reseau, ctx, sorte)
    pad = ctx == PAD
    q = reseau.requete(etat)
    J = opt.shape[2]
    e = reseau.plongement(opt) + reseau.position_option(torch.arange(J, device=opt.device))[None, None]
    present = (opt != PAD).unsqueeze(-1)
    moyenne = (e * present).sum(2) / present.sum(2).clamp(min=1)
    maximum = e.masked_fill(~present, -1e4).max(2).values
    o = reseau.option(torch.cat([moyenne, maximum, traits], -1))
    lu, _ = reseau.attention(o + q[:, None], h, h, key_padding_mask=pad)
    s = reseau.score(torch.cat([o, lu, o * q[:, None], traits], -1)).squeeze(-1)
    if reseau.avec_tuteur:
        s = s + reseau.poids_tuteur(sorte) * traits[..., 0] * 5.0
    return s.masked_fill(~masque, float("-inf")), etat


def lot_de_contextes(ctxs: list[list[int]], sortes: list[int], dev) -> tuple:
    import numpy as np
    import torch
    L = max(len(c) for c in ctxs)
    m = np.zeros((len(ctxs), L), dtype=np.int64)
    for b, c in enumerate(ctxs):
        m[b, : len(c)] = c
    return torch.from_numpy(m).to(dev), torch.tensor(sortes, dtype=torch.long, device=dev)


class EstimateurDeValeur:
    """La tête de valeur et le nom du marcheur gelé dont elle lit l'état. Dans la recherche, elle est appliquée à l'état calculé par le
    passage qui range les options (`RechercheBoucle._log_probs_reseau`) : le marcheur qui cherche doit être celui de la tête."""

    def __init__(self, tete, dev, marcheur: str):
        self.tete, self.appareil, self.marcheur = tete, dev, marcheur

    @staticmethod
    def tete_neuve(d: int):
        import torch.nn as nn
        return nn.Sequential(nn.Linear(2 * d, d), nn.GELU(), nn.Linear(d, 1))

    @classmethod
    def charger(cls, nom: str, dev):
        import torch
        x = torch.load(MODELES / f"{nom}.pt", map_location="cpu", weights_only=False)
        tete = cls.tete_neuve(x["d"]).to(dev)
        tete.load_state_dict(x["etat"])
        tete.eval()
        return cls(tete, dev, x["marcheur"])

    def log_v(self, etats_reseau):
        import torch
        with torch.no_grad():
            return torch.nn.functional.logsigmoid(self.tete(etats_reseau).squeeze(-1))


def prefixes_de_la_collecte(tour: int, nom: str = "collecte") -> Path:
    """Rejoue les programmes gardés pendant la collecte (verts jugés, rouges échantillonnés) et écrit, pour chaque tâche, ses préfixes
    distincts avec leur issue : `valeur-<nom>.jsonl.gz`, une ligne par tâche {"id", "jeu", "cote", "prefixes": [[sorte, site, texte,
    poids juste, poids total]]}."""
    from code_sachable.listes import ComptesDomaine
    from code_sachable.taches import lire
    dossier = DOSSIER / f"tour{tour}"
    resultats = [json.loads(l) for l in (dossier / f"{nom}.resultats.jsonl").open(encoding="utf-8")]
    a = {"cotes": sorted({r["cote"] for r in resultats if r["jeu"] == "mbpp-full"}), "jeu": "mbpp-full",
         "fabrique": sorted({r["tranche"] for r in resultats if r.get("tranche") is not None}) or None, "par_origine": 10 ** 6}
    taches = {t["id"]: t for t in charger_taches(a)}
    reglage = json.loads((dossier / f"{nom}.bilan.json").read_text(encoding="utf-8")).get("réglage", {})
    T, env = _environnement_et_tuteurs(bool(reglage.get("appris")))
    codes_train = [(t["id"], t["code"]) for t in lire("mbpp-full") if t["cote"] == "train"]
    sortie = dossier / f"valeur-{nom}.jsonl.gz"
    n_pref = 0
    with gzip.open(sortie, "wt", encoding="utf-8") as f:
        for r in resultats:
            t = taches.get(r["id"])
            if t is None or not (r.get("verts") or r.get("rouges")):
                continue
            tr, voulue = tache_de_recherche(t)
            _base_des_tuteurs(T).domaine = ComptesDomaine([c for i, c in codes_train if i != voulue])
            _base_des_tuteurs(T)._cache.clear()
            T._cache.clear()
            env._listes.clear()
            n_verts = len(r.get("verts") or [])
            n_rouges = len(r.get("rouges") or [])
            poids_rouge = max(1.0, (r.get("essayes_total", 0) - n_verts) / n_rouges) if n_rouges else 1.0
            issues = [(v["choix"], 1.0 if v.get("juste_strict") else 0.0, 1.0) for v in r.get("verts") or []] + \
                     [(x["choix"], 0.0, poids_rouge) for x in r.get("rouges") or []]
            pref: dict = {}
            for choix, y, w in issues:
                pas = rejouer(env, tr, choix, avec_options=False)
                if pas is None:
                    continue
                for p in pas:
                    c = pref.setdefault((p["sorte"], p["site"], p["texte"]), [0.0, 0.0])
                    c[0] += w * y
                    c[1] += w
            n_pref += len(pref)
            f.write(json.dumps({"id": r["id"], "jeu": t["jeu"], "cote": t["cote"],
                                "prefixes": [[*k, round(v[0], 3), round(v[1], 3)] for k, v in pref.items()]},
                               ensure_ascii=False) + "\n")
    print(f"{sortie} : {n_pref} préfixes", flush=True)
    return sortie


def _partie_dev(ident: str) -> bool:
    """Une tâche sur cinq (empreinte de l'identifiant) sert au dev de la tête de valeur quand train et dev viennent du même fichier."""
    import hashlib
    return hashlib.blake2b(ident.encode(), digest_size=2).digest()[0] % 5 == 0


def _etats_des_prefixes(reseau, fichiers: list[Path], dev, taches: dict, garder=None) -> tuple:
    """Les états gelés [N, 2d], les cibles (part de juste), les poids (chaque tâche pèse autant) et la tâche de chaque préfixe."""
    import numpy as np
    import torch
    from code_sachable.marcheur import SORTES, Specification, contexte
    X, Y, W, ids = [], [], [], []
    for fch in fichiers:
        with gzip.open(fch, "rt", encoding="utf-8") as f:
            for l in f:
                x = json.loads(l)
                t = taches.get(x["id"])
                if t is None or not x["prefixes"] or (garder is not None and not garder(x["id"])):
                    continue
                spec = Specification(tache_de_recherche(t)[0])
                ctxs = [contexte(spec, s, site, texte, reseau.config.get("anonyme", False)) for s, site, texte, _, _ in x["prefixes"]]
                sortes = [SORTES.index(s) if s in SORTES else 0 for s, *_ in x["prefixes"]]
                with torch.no_grad():
                    for k in range(0, len(ctxs), 256):
                        c, s = lot_de_contextes(ctxs[k:k + 256], sortes[k:k + 256], dev)
                        X.append(encoder_contexte(reseau, c, s)[1].cpu().numpy())
                n = len(x["prefixes"])
                Y += [p[3] / max(p[4], 1e-9) for p in x["prefixes"]]
                W += [1.0 / n] * n
                ids += [x["id"]] * n
    return np.concatenate(X), np.asarray(Y, dtype=np.float32), np.asarray(W, dtype=np.float32), ids


def entrainer_valeur(tour: int, fichiers_train: list[str], fichiers_dev: list[str], marcheur: str, nom: str, epoques: int = 40) -> dict:
    """Entraîne la tête de valeur (entropie croisée sur la part de juste, chaque tâche pesant autant) ; mesure l'aire sous la courbe
    ROC sur les préfixes du dev (positif : au moins un programme juste en descend)."""
    import torch
    from code_sachable.entrainer import appareil, charger
    dev = appareil()
    torch.manual_seed(0)
    reseau = charger(marcheur, dev)
    taches = {t["id"]: t for t in charger_taches({"cotes": ["train", "validation"], "jeu": "mbpp-full",
                                                   "fabrique": list(range(100)), "par_origine": 10 ** 6})}
    meme = sorted(fichiers_train) == sorted(fichiers_dev)
    Xt, Yt, Wt, _ = _etats_des_prefixes(reseau, [Path(f) for f in fichiers_train], dev, taches,
                                        (lambda i: not _partie_dev(i)) if meme else None)
    Xd, Yd, Wd, _ = _etats_des_prefixes(reseau, [Path(f) for f in fichiers_dev], dev, taches, _partie_dev if meme else None)
    tete = EstimateurDeValeur.tete_neuve(reseau.config["d"]).to(dev)
    opt = torch.optim.AdamW(tete.parameters(), lr=1e-3, weight_decay=0.01)
    xt, yt, wt = (torch.from_numpy(v).to(dev) for v in (Xt, Yt, Wt))
    xd = torch.from_numpy(Xd).to(dev)
    wt = wt / wt.mean()
    meilleur, journal = None, []
    for ep in range(epoques):
        tete.train()
        perm = torch.randperm(len(xt), device=dev)
        for k in range(0, len(perm), 512):
            i = perm[k:k + 512]
            perte = (torch.nn.functional.binary_cross_entropy_with_logits(tete(xt[i]).squeeze(-1), yt[i], reduction="none")
                     * wt[i]).mean()
            opt.zero_grad()
            perte.backward()
            opt.step()
        tete.eval()
        with torch.no_grad():
            pd = torch.sigmoid(tete(xd).squeeze(-1)).cpu().numpy()
        auc = aire_roc(pd, Yd > 0, Wd)
        journal.append({"époque": ep + 1, "perte": round(float(perte), 4), "aire ROC dev": round(auc, 4)})
        if meilleur is None or auc > meilleur[0]:
            meilleur = (auc, ep + 1, {k: v.detach().cpu().clone() for k, v in tete.state_dict().items()})
    MODELES.mkdir(parents=True, exist_ok=True)
    torch.save({"marcheur": marcheur, "d": reseau.config["d"], "etat": meilleur[2], "journal": journal}, MODELES / f"{nom}.pt")
    b = {"tête": nom, "marcheur": marcheur, "préfixes train": len(Xt), "préfixes dev": len(Xd),
         "préfixes train à issue juste": int((Yt > 0).sum()), "préfixes dev à issue juste": int((Yd > 0).sum()),
         "meilleure époque": meilleur[1], "aire ROC dev": round(meilleur[0], 4), "journal": journal}
    (DOSSIER / f"tour{tour}" / f"{nom}.bilan.json").write_text(json.dumps(b, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in b.items() if k != "journal"}, ensure_ascii=False), flush=True)
    return b


def aire_roc(score, positif, poids=None) -> float:
    """L'aire sous la courbe ROC pondérée : probabilité qu'un préfixe positif tiré soit mieux noté qu'un négatif tiré (ex aequo : ½)."""
    import numpy as np
    score = np.asarray(score)
    positif = np.asarray(positif, dtype=bool)
    poids = np.ones(len(score)) if poids is None else np.asarray(poids, dtype=np.float64)
    ordre = np.argsort(score, kind="mergesort")
    s, p, w = score[ordre], positif[ordre], poids[ordre]
    wp, wn = (w * p).sum(), (w * ~p).sum()
    if wp == 0 or wn == 0:
        return float("nan")
    cumul_neg, total, i = 0.0, 0.0, 0
    while i < len(s):
        j = i
        while j < len(s) and s[j] == s[i]:
            j += 1
        neg_bloc, pos_bloc = (w[i:j] * ~p[i:j]).sum(), (w[i:j] * p[i:j]).sum()
        total += pos_bloc * (cumul_neg + 0.5 * neg_bloc)
        cumul_neg += neg_bloc
        i = j
    return float(total / (wp * wn))


def fusionner(tour: int, nom: str, fichiers: list[str]) -> dict:
    """Réunit plusieurs fichiers de résultats d'une même mesure faite en morceaux (`--ids`) : une ligne par tâche (la dernière lue
    l'emporte : un morceau refait remplace l'erreur d'avant), puis le bilan `<nom>.bilan.json` du tour."""
    lignes = {}
    for f in fichiers:
        for l in open(f, encoding="utf-8"):
            r = json.loads(l)
            if r["id"] not in lignes or "erreur" not in r:
                lignes[r["id"]] = r
    dossier = DOSSIER / f"tour{tour}"
    resultats = [lignes[i] for i in sorted(lignes)]
    with (dossier / f"{nom}.resultats.jsonl").open("w", encoding="utf-8") as g:
        for r in resultats:
            g.write(json.dumps(r, ensure_ascii=False) + "\n")
    b = bilan(resultats)
    b["fichiers"] = fichiers
    (dossier / f"{nom}.bilan.json").write_text(json.dumps(b, ensure_ascii=False, indent=1), encoding="utf-8")
    print(nom, json.dumps({k: v for k, v in b.items() if k not in ("justes", "justes à la lecture", "fichiers")}, ensure_ascii=False))
    return b


# ═══════════════════════════════ 8. les cas concrets ═══════════════════════════════

def comparer(fichier_a: str, fichier_b: str) -> dict:
    """Les tâches justes (juge strict, premier vert) dans une mesure et pas dans l'autre."""
    A = {json.loads(l)["id"]: json.loads(l) for l in open(fichier_a, encoding="utf-8")}
    B = {json.loads(l)["id"]: json.loads(l) for l in open(fichier_b, encoding="utf-8")}
    ja = {i for i, r in A.items() if r.get("juste_strict")}
    jb = {i for i, r in B.items() if r.get("juste_strict")}
    sortie = {"gagnées": sorted(jb - ja), "perdues": sorted(ja - jb), "communes": len(ja & jb)}
    for i in sortie["gagnées"] + sortie["perdues"]:
        sortie[i] = {"a": (A[i].get("essayes"), A[i].get("verdict_strict"), A[i].get("programme")),
                     "b": (B[i].get("essayes"), B[i].get("verdict_strict"), B[i].get("programme"))}
    print(json.dumps(sortie, ensure_ascii=False, indent=1))
    return sortie


def chemin_sous_les_reseaux(ident: str, rangs: list[int], modeles: list[str], appris: bool = False) -> list[dict]:
    """Pour un programme trouvé (`rangs` = rang de l'option prise à chaque trou), à chaque pas : l'option, son rang chez le tuteur, et
    pour chaque réseau sa probabilité et son rang sous le score de la recherche (log p_tuteur + log p_réseau, λ = 1) — ce qui a changé
    dans les choix d'un réseau à l'autre."""
    import torch
    from code_sachable.entrainer import charger
    from code_sachable.marcheur import Politique, Specification
    from code_sachable.recherche import _log_softmax
    dev = torch.device("cpu")
    T, env = _environnement_et_tuteurs(appris)
    t = next(x for c in ("test", "validation", "train") for x in taches_mbpp("mbpp-full", c) if x["id"] == ident)
    spec = Specification(t)
    pols = {m: Politique(charger(m, dev), dev) for m in modeles}
    e = env.commencer(t)
    sortie = []
    for r in rangs:
        i = r - 1
        ligne = {"trou": e.pile[0].sorte, "option": str(e.options[i][0])[:80], "rang tuteur": r, "options": len(e.options)}
        lt = _log_softmax([o[1] for o in e.options])
        for m, pol in pols.items():
            rech = RechercheBoucle(env, pol, 1.0)
            lr = rech._log_probs_reseau(spec, [e])[0]
            plancher = min(lr)
            c = [a + (lr[k] if k < len(lr) else plancher) for k, a in enumerate(lt)]
            ligne[m] = {"p réseau": round(float(torch.tensor(lr).exp()[i]) if i < len(lr) else 0.0, 3),
                        "rang recherche": 1 + sum(1 for x in c if x > c[i])}
        sortie.append(ligne)
        e = env.suivant(e, i)
    for x in sortie:
        print(json.dumps(x, ensure_ascii=False))
    return sortie


# ═══════════════════════════════ les commandes ═══════════════════════════════

def main() -> None:
    p = argparse.ArgumentParser()
    sous = p.add_subparsers(dest="commande", required=True)
    for nom in ("collecter", "mesurer"):
        x = sous.add_parser(nom)
        x.add_argument("--tour", type=int, required=True)
        x.add_argument("--modele", default=None, help="défaut : collecter → le réseau du tour précédent ; mesurer → celui du tour")
        x.add_argument("--lam", type=float, default=1.0)
        x.add_argument("--budget", type=int, default=1000)
        x.add_argument("--temps", type=float, default=90.0)
        x.add_argument("--jeu", default="mbpp-full")
        x.add_argument("--cotes", nargs="*", default=None)
        x.add_argument("--fabrique", nargs="*", type=int, default=None, help="tranches de la fabrique I4 (`tranches`)")
        x.add_argument("--limite", type=int, default=None)
        x.add_argument("--limite-fabrique", type=int, default=None)
        x.add_argument("--ids", nargs="*", default=None)
        x.add_argument("--ouvriers", type=int, default=2)
        x.add_argument("--sortie", default=None)
        x.add_argument("--valeur", default=None)
        x.add_argument("--mu", type=float, default=0.0)
        x.add_argument("--coupe", type=float, default=None)
        x.add_argument("--appris", action="store_true", help="les fonctions apprises d'I3 comme options de gabarit")
        x.add_argument("--i2", action="store_true", help="collecter : chercher avec la recherche par les valeurs d'I2 (+ I1)")
        x.add_argument("--effets", type=int, default=3, help="avec --i2 : propositions d'I1 essayées d'abord")
        x.add_argument("--part", default=None, help="k/n : la k-ième tranche sur n des tâches")
        x.add_argument("--sauf", nargs="*", default=None, help="fichiers de résultats dont les tâches sont sautées")
        x.add_argument("--par-origine", type=int, default=2)
        x.add_argument("--jeux-fabrique", nargs="*", default=None, help="i4-corpus, i4-mbpp-variante (défaut : les deux)")
        x.add_argument("--pas-fabrique", type=int, default=1)
        x.add_argument("--debut-fabrique", type=int, default=0, help="première tâche (dans l'ordre de difficulté) avant le pas")
        x.add_argument("--verts-max", type=int, default=40)
        x.add_argument("--demos-max", type=int, default=2)
        x.add_argument("--sauf-resolues", action="store_true", help="collecter : sauter les tâches déjà résolues aux tours d'avant")
    x = sous.add_parser("entrainer")
    x.add_argument("--tour", type=int, required=True)
    x.add_argument("--epoques", type=int, default=30)
    x.add_argument("--references", action="store_true", help="ajouter les références décomposées directement (`references`)")
    x.add_argument("--mbpp-seul", action="store_true", help="seulement les démonstrations trouvées sur MBPP train et ses variantes")
    x.add_argument("--nom", default=None)
    x = sous.add_parser("affiner")
    x.add_argument("--tour", type=int, required=True)
    x.add_argument("--depart", required=True)
    x.add_argument("--nom", required=True)
    x.add_argument("--epoques", type=int, default=10)
    x.add_argument("--lr", type=float, default=1e-4)
    x = sous.add_parser("references")
    x.add_argument("--jeu", choices=("fabrique", "corpus-court"), required=True)
    x.add_argument("--part", default=None)
    x = sous.add_parser("tranches")
    x.add_argument("--taille", type=int, default=500)
    x = sous.add_parser("valeur-prefixes")
    x.add_argument("--tour", type=int, required=True)
    x.add_argument("--nom", default="collecte")
    x = sous.add_parser("valeur-entrainer")
    x.add_argument("--tour", type=int, required=True)
    x.add_argument("--train", nargs="+", required=True)
    x.add_argument("--dev", nargs="+", required=True)
    x.add_argument("--marcheur", required=True)
    x.add_argument("--nom", required=True)
    x.add_argument("--epoques", type=int, default=40)
    x = sous.add_parser("fusionner")
    x.add_argument("--tour", type=int, required=True)
    x.add_argument("--nom", required=True)
    x.add_argument("fichiers", nargs="+")
    x = sous.add_parser("comparer")
    x.add_argument("a")
    x.add_argument("b")
    x = sous.add_parser("chemin")
    x.add_argument("--id", required=True)
    x.add_argument("--fichier", required=True, help="la mesure dont on prend le premier vert")
    x.add_argument("--modeles", nargs="+", required=True)
    x.add_argument("--appris", action="store_true")
    sous.add_parser("courbe")
    a = vars(p.parse_args())
    c = a.pop("commande")
    if c == "collecter":
        a.update(modele=a["modele"] or nom_du_modele(a["tour"]), rouges=40, demontrer=True, juge_ancien=False,
                 cotes=a["cotes"] if a["cotes"] is not None else ["train"])
        lancer(a, a["sortie"] or "collecte")
    elif c == "mesurer":
        a.update(modele=a["modele"] or modele_appris(a["tour"]), verts_max=1, rouges=0, demontrer=False, juge_ancien=True,
                 cotes=a["cotes"] if a["cotes"] is not None else ["test"])
        lancer(a, a["sortie"] or f"mesure-{a['jeu']}-{'+'.join(a['cotes'])}-b{a['budget']}")
    elif c == "entrainer":
        entrainer_tour(a["tour"], a["epoques"], a["references"], a["nom"], a["mbpp_seul"])
    elif c == "affiner":
        affiner(a["tour"], a["depart"], a["nom"], a["epoques"], a["lr"])
    elif c == "references":
        decomposer_references(a["jeu"], a["part"])
    elif c == "tranches":
        preparer_tranches(a["taille"])
    elif c == "valeur-prefixes":
        prefixes_de_la_collecte(a["tour"], a["nom"])
    elif c == "valeur-entrainer":
        entrainer_valeur(a["tour"], a["train"], a["dev"], a["marcheur"], a["nom"], a["epoques"])
    elif c == "fusionner":
        fusionner(a["tour"], a["nom"], a["fichiers"])
    elif c == "comparer":
        comparer(a["a"], a["b"])
    elif c == "chemin":
        r = next(json.loads(l) for l in open(a["fichier"], encoding="utf-8") if json.loads(l)["id"] == a["id"])
        chemin_sous_les_reseaux(a["id"], [c[2] for c in r["choix"]], a["modeles"], a["appris"])
    else:
        courbe()


if __name__ == "__main__":
    main()
