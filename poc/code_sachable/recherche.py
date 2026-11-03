"""C4 suite, leviers 1 et 2 : le solveur meilleur d'abord de C3, avec le tuteur de l'énoncé, puis avec le score du réseau du marcheur.

À quoi ça sert : C4 a mesuré le marcheur en faisceau (il s'arrête à 4 B programmes, 512 au plus) ; le solveur de C3, meilleur d'abord, va
jusqu'à 10 000 programmes et trouve plus (38 justes contre 15). Ce module met le réseau DANS la recherche meilleur d'abord.

Les deux modes, sur un cas réel (MBPP 12, `def sort_matrix(M):`) :
- **`solveur`** : le solveur de C3 tel quel (`solveur.Solveur`, listes coupées à 10 instructions, 10 gabarits, 8 noms…, score d'une
  option = sa part dans la liste coupée), avec les tuteurs de C2 (`principal`) ou le tuteur de l'énoncé (`enonce`, levier 1) ;
- **`reseau`** : la même recherche meilleur d'abord, mais dans l'environnement du marcheur (`demonstrations.Environnement`, listes larges :
  160 instructions, 128 gabarits…) et avec un score qui combine les deux : pour chaque option i d'un trou,
  c_i = log p_tuteur(i) + λ · log p_réseau(i) (p_tuteur = les scores du tuteur renormalisés sur la liste, p_réseau = la sortie du
  marcheur) ; les K meilleures selon c sont gardées (K = la coupe du solveur pour la sorte du trou : 10 instructions, 10 gabarits, 8
  noms…) et renormalisées. λ = 0 : le tuteur seul dans les listes larges (le témoin de ce mode) ; λ réglé sur MBPP validation. Au trou du
  nom appelé de `⟨nom⟩(⟨nom⟩, ⟨mot-clé⟩=⟨nom⟩)`, le tuteur met `sorted` 2ᵉ ; si le réseau le met 1ᵉʳ avec une probabilité 0,6, c monte
  `sorted` au premier rang et la recherche essaie d'abord les programmes qui l'appellent.

Le réseau coûte un passage par état développé : les états nouveaux sont gardés en attente et passés au réseau par lots de 64 (la file
n'est donc meilleur d'abord qu'à un lot près). Deux chemins mènent souvent au même programme partiel (gabarit entier, ou étage puis
feuilles) : un seul est gardé, le premier sorti (le plus probable). Le **budget** est le nombre de programmes complets distincts
exécutés avec les tests visibles (10, 100, 1 000, 10 000) ; on s'arrête au premier vert, jugé ensuite comme en C4 (assertions
« challenge » s'il y en a ET juge par différence).

Commandes (depuis `poc/`) :
    ./lancer.sh --fils-libres ../.venv/bin/python -m code_sachable.recherche lancer --mode solveur --tuteur enonce --ouvriers 4
    ./lancer.sh --fils-libres ../.venv/bin/python -m code_sachable.recherche lancer --mode reseau --nom marcheur-code-3m --lam 1 --ouvriers 4
"""

from __future__ import annotations

import argparse
import heapq
import json
import math
import sys
import time
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parent.parent
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from code_sachable.solveur import COUPES, LOT  # noqa: E402

MESURES = RACINE_POC / "data" / "mesures" / "marcheur-code-c4b"
BUDGETS = (10, 100, 1000, 10_000)
SORTE_DE_COUPE = {"nom_local": "nom", "module_from": "module"}


def _log_softmax(v: list[float]) -> list[float]:
    m = max(v)
    s = math.log(sum(math.exp(x - m) for x in v)) + m
    return [x - s for x in v]


class RechercheReseau:
    """La recherche meilleur d'abord dans l'environnement du marcheur, score = log p_tuteur + λ · log p_réseau (voir le docstring du
    module). `politique` None ou λ = 0 : le tuteur seul."""

    def __init__(self, env, politique, lam: float, budget: int = 10_000, temps_max: float = 300.0, lot: int = 64,
                 pops_max: int = 600_000, coupes: dict | None = None, options_reseau: int = 64):
        self.env = env
        self.politique = politique
        self.lam = lam
        self.budget = budget
        self.temps_max = temps_max
        self.lot = lot
        self.pops_max = pops_max
        self.coupes = coupes or COUPES
        self.options_reseau = options_reseau
        self.cle_avec_trous = True           # False : le dédoublonnage de C4, sur le texte seul (voir `resoudre`)

    def ordonner(self, spec, etats: list) -> None:
        """Fixe `e.ordre` = [(indice de l'option, log-score combiné renormalisé sur les K gardées)] pour chaque état. Le réseau ne lit
        que les `options_reseau` premières options du tuteur (64 : le choix de la référence y est 95 % du temps en C4) ; les autres
        gardent leur seul score de tuteur (un réseau qui ne les a pas lues ne peut pas les faire monter)."""
        if not etats:
            return
        reseau = self.politique is not None and self.lam > 0
        lps = self._log_probs_reseau(spec, etats) if reseau else None
        for k, e in enumerate(etats):
            lt = _log_softmax([o[1] for o in e.options])
            if reseau:
                lr = lps[k]
                plancher = min(lr) if lr else 0.0
                c = [a + self.lam * (lr[i] if i < len(lr) else plancher) for i, a in enumerate(lt)]
            else:
                c = lt
            sorte = e.pile[0].sorte
            K = self.coupes.get(SORTE_DE_COUPE.get(sorte, sorte), 8)
            garde = sorted(range(len(c)), key=lambda i: -c[i])[:K]
            norm = _log_softmax([c[i] for i in garde])
            e.ordre = list(zip(garde, norm))

    def _log_probs_reseau(self, spec, etats: list) -> list:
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
                lp = torch.log_softmax(pol.reseau(lot), -1).cpu().numpy()
                for b in range(lp.shape[0]):
                    sortie.append(lp[b, : len(pas[k + b]["opt"])].tolist())
        return sortie

    def resoudre(self, tache: dict, bac, tests_filtre: list[str]) -> dict:
        from code_sachable.marcheur import Specification
        env = self.env
        t0 = time.perf_counter()
        spec = Specification(tache)
        e0 = env.commencer(tache)
        self.ordonner(spec, [e0])
        file: list = []
        compteur = 0

        def pousser(e, k: int):
            nonlocal compteur
            if k < len(e.ordre):
                compteur += 1
                heapq.heappush(file, (-(e.logp + e.ordre[k][1]), compteur, e, k))

        pousser(e0, 0)
        vus, partiels = set(), set()
        lot_progs: list = []
        essayes, pops, etats_reseau = 0, 0, 0
        trouve = None

        def tester() -> None:
            nonlocal trouve, essayes
            del lot_progs[max(0, self.budget - essayes):]
            res = bac.tester([p for p, _ in lot_progs], tests_filtre, tache.get("setup", ""), arret_au_premier_vert=True)
            for (p, e), (etat, _) in zip(lot_progs, res):
                essayes += 1
                if etat == "vert":
                    trouve = (essayes, p, e)
                    break
            lot_progs.clear()

        while file and trouve is None and essayes + len(lot_progs) < self.budget and pops < self.pops_max \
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
                # le dédoublonnage : deux chemins mènent au même programme partiel (gabarit entier, ou étage puis feuilles). Le texte
                # seul ne suffit pas : `return ⟨?⟩` après `renvoi{valeur:appel}` et après `renvoi{valeur:opération_binaire}` ont le
                # même texte mais pas le même trou (racine Call ou BinOp) ; dédoublonner sur le texte seul (C4) garde le premier et
                # jette tous les `return a ⊕ b`. La clé porte donc aussi chaque trou restant (sorte, place, racines permises).
                cle = (n.texte_marque, tuple((t.sorte, t.site, t.place, t.racines, t.f1, t.f2, t.profondeur) for t in n.pile)) \
                    if self.cle_avec_trous else n.texte_marque
                if cle in partiels:
                    continue
                partiels.add(cle)
                nouveaux.append(n)
            self.ordonner(spec, nouveaux)
            etats_reseau += len(nouveaux)
            for n in nouveaux:
                pousser(n, 0)
            if len(lot_progs) >= LOT:
                tester()
        if trouve is None and lot_progs and essayes < self.budget:
            tester()
        sortie = {"id": tache["id"], "resolu": trouve is not None, "essayes": trouve[0] if trouve else essayes,
                  "secondes": round(time.perf_counter() - t0, 2), "pops": pops, "etats": etats_reseau,
                  "fin": "vert" if trouve else ("budget" if essayes >= self.budget else "temps" if time.perf_counter() - t0
                                                >= self.temps_max else "file vide" if not file else "pops")}
        if trouve:
            sortie["programme"] = trouve[1]
            sortie["logp"] = round(trouve[2].logp, 3)
            sortie["choix"] = [list(c) for c in trouve[2].choix]
        return sortie


# ═══════════════════════════════ le lancement parallèle ═══════════════════════════════

def tache_du_protocole(t: dict) -> dict:
    """La tâche telle que la recherche et le juge la voient (protocole A). MBPP : les 3 assertions filtrent, les « challenge » jugent.
    HumanEval : les exemples de la docstring (`>>> f(3.5)` puis `0.5`, écrits en assertions) filtrent, la fonction `check` du jeu
    juge comme les « challenge » de MBPP ; le juge par différence part des exemples de la docstring."""
    from code_sachable.taches import appliquer_protocole
    t = appliquer_protocole(t, "A")
    if t["jeu"] == "humaneval":
        return dict(t, tests=t.get("exemples_docstring") or t["tests"], tests_caches=t["tests"])
    return t


def _taches(jeu: str, cote: str, limite: int | None):
    from code_sachable.taches import lire
    ts = [tache_du_protocole(t) for t in lire(jeu)
          if t["cote"] == cote and t.get("analysable") and t.get("reference_verte", True)
          and (t["jeu"] != "humaneval" or t.get("exemples_docstring"))]      # HumanEval : sans exemple, `check` filtrerait et jugerait
    return ts[:limite]


def _ouvrier(rang: int, ouvriers: int, a: dict, chemin: str) -> None:
    import torch
    from code_sachable.bac import Bac
    from code_sachable.entrainer import appareil, charger, juger_reponse
    taches = _taches(a["jeu"], a["cote"], a["limite"])
    if a["tuteur"] == "enonce":
        from code_sachable.enonce import environnement_enonce, solveur_enonce, tuteurs_enonce
        T = tuteurs_enonce()
        if a.get("reglage"):
            T.regler_enonce(**a["reglage"])
    else:
        from code_sachable.demonstrations import tuteurs_principaux
        T = tuteurs_principaux()
    if a.get("repli_places"):
        T.repli_places = a["repli_places"]          # C4c, pas 3 : le repli des gabarits sur toutes les places
    if a.get("part_entiers"):
        T.part_entiers = a["part_entiers"]          # C4c, pas 3 : la part des gabarits entiers (le reste aux étages)
    if a["mode"] == "solveur":
        if a["tuteur"] == "enonce":
            moteur = solveur_enonce(T, "tuteurs", a["budget"], a["temps"])
        else:
            from code_sachable.solveur import Solveur
            moteur = Solveur(T, "tuteurs", a["budget"], a["temps"])
    else:
        from code_sachable.marcheur import Politique
        # les bornes du programme : celles de l'environnement du marcheur (16 instructions, 4 blocs imbriqués, 8 étages) ou celles du
        # solveur de C3 (6, 2, 2) ; les listes sont les mêmes, seules les options qui dépasseraient une borne sont retirées
        bornes = {"instr_max": 6, "profondeur_max": 2, "etages_max": 2} if a.get("bornes") == "c3" else {}
        if a["tuteur"] == "enonce":
            env = environnement_enonce(T, **bornes)
        else:
            from code_sachable.demonstrations import Environnement
            env = Environnement(T, **bornes)
        pol = None
        if a["nom"] and a["lam"] > 0:
            torch.set_num_threads(2)
            dev = appareil()
            pol = Politique(charger(a["nom"], dev), dev)
        moteur = RechercheReseau(env, pol, a["lam"], a["budget"], a["temps"], lot=a.get("lot") or 64)
    faits = set(a.get("faits") or ())
    taches = [t for t in taches if t["id"] not in faits]
    with Bac(delai=0.5) as bac, open(chemin, "w", encoding="utf-8") as f:
        for k, t in enumerate(taches):
            if k % ouvriers != rang:
                continue
            filtre = t["tests"]                     # protocole A (`tache_du_protocole`)
            try:
                r = moteur.resoudre(t, bac, filtre)
            except Exception as x:                  # une erreur du moteur sur une tâche ne doit pas arrêter l'ouvrier
                r = {"id": t["id"], "resolu": False, "essayes": 0, "erreur": f"{type(x).__name__}: {x}"[:200]}
            if r["resolu"]:
                r.update(juger_reponse(t, r["programme"], bac))
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
            f.flush()


def bilan(resultats: list[dict], n: int) -> dict:
    """Verts et justes (challenge et différence) par budget ; programmes essayés ; fins de recherche."""
    from collections import Counter
    verts = [r for r in resultats if r["resolu"]]
    sortie = {"tâches": n,
              "verts par budget": {b: sum(1 for r in verts if r["essayes"] <= b) for b in BUDGETS},
              "justes par budget": {b: sum(1 for r in verts if r.get("juste") and r["essayes"] <= b) for b in BUDGETS},
              "justes par différence seule par budget": {b: sum(1 for r in verts if r.get("verdict") == "juste par différence"
                                                                 and r["essayes"] <= b) for b in BUDGETS},
              "dégénérés": sum(1 for r in verts if r.get("verdict") == "dégénéré"),
              "fins": dict(Counter(r.get("fin", "?") for r in resultats)),
              "erreurs": sum(1 for r in resultats if "erreur" in r),
              "secondes (médiane)": sorted(r.get("secondes", 0) for r in resultats)[len(resultats) // 2] if resultats else 0,
              "secondes (total)": round(sum(r.get("secondes", 0) for r in resultats)),
              "justes": sorted(r["id"] for r in verts if r.get("juste"))}
    return sortie


def lancer(a: dict) -> dict:
    import multiprocessing as mp
    n = len(_taches(a["jeu"], a["cote"], a["limite"]))
    DOSSIER = RACINE_POC / "data" / "mesures" / a["dossier"] if a.get("dossier") else MESURES
    DOSSIER.mkdir(parents=True, exist_ok=True)
    nom = a["sortie"] or (f"{a['mode']}-{a['tuteur']}-{a['jeu']}-{a['cote']}"
                          + (f"-{a['nom']}-lam{a['lam']:g}" if a["mode"] == "reseau" else "") + f"-b{a['budget']}"
                          + ("-bornes-c3" if a.get("bornes") == "c3" else "") + (f"-lot{a['lot']}" if (a.get("lot") or 64) != 64 else "")
                          + (f"-repli{a['repli_places']:g}" if a.get("repli_places") else "")
                          + (f"-entiers{a['part_entiers']:g}" if a.get("part_entiers") else ""))
    t0 = time.perf_counter()
    anciens = []
    if a.get("reprendre") and (DOSSIER / f"{nom}.jsonl").exists():
        # reprise : les tâches déjà faites (sans erreur) sont gardées, les autres refaites
        anciens = [r for r in (json.loads(l) for l in (DOSSIER / f"{nom}.jsonl").open(encoding="utf-8")) if "erreur" not in r]
        a = dict(a, faits=[r["id"] for r in anciens])
    ctx = mp.get_context("spawn")
    procs, chemins = [], []
    for r in range(a["ouvriers"]):
        chemin = str(DOSSIER / f"{nom}.part{r}.jsonl")
        chemins.append(chemin)
        p = ctx.Process(target=_ouvrier, args=(r, a["ouvriers"], a, chemin))
        p.start()
        procs.append(p)
    for p in procs:
        p.join()
    resultats = anciens + [json.loads(l) for c in chemins for l in open(c, encoding="utf-8")]
    resultats.sort(key=lambda r: r["id"])
    with (DOSSIER / f"{nom}.jsonl").open("w", encoding="utf-8") as f:
        for r in resultats:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    for c in chemins:
        Path(c).unlink()
    b = bilan(resultats, n)
    b.update(réglage={k: a.get(k) for k in ("mode", "tuteur", "nom", "lam", "budget", "temps", "jeu", "cote", "bornes")},
             secondes_au_mur=round(time.perf_counter() - t0))
    (DOSSIER / f"{nom}.bilan.json").write_text(json.dumps(b, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in b.items() if k != "justes"}, ensure_ascii=False), flush=True)
    return b


def rejuger(chemin: Path, jeu: str = "mbpp-full") -> dict:
    """Juge de nouveau, comme ici (challenge ET différence), un fichier de résultats du solveur de C3 (`data/connaissance/c2c3/
    solveur-*.jsonl`, dont le juge ne demandait que la différence) ; écrit `<nom>.rejuge.bilan.json` dans `MESURES`."""
    from code_sachable.bac import Bac
    from code_sachable.entrainer import juger_reponse
    from code_sachable.taches import lire
    taches = {t["id"]: tache_du_protocole(t) for t in lire(jeu)}
    resultats = [json.loads(l) for l in chemin.open(encoding="utf-8")]
    with Bac(delai=0.5) as bac:
        for r in resultats:
            if r["resolu"]:
                r.update(juger_reponse(taches[r["id"]], r["programme"], bac))
    b = bilan(resultats, len(resultats))
    MESURES.mkdir(parents=True, exist_ok=True)
    (MESURES / f"{chemin.stem}.rejuge.bilan.json").write_text(json.dumps(b, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in b.items() if k != "justes"}, ensure_ascii=False), flush=True)
    return b


def main() -> None:
    p = argparse.ArgumentParser()
    sous = p.add_subparsers(dest="commande", required=True)
    x = sous.add_parser("rejuger")
    x.add_argument("fichier")
    x.add_argument("--jeu", default="mbpp-full")
    x = sous.add_parser("lancer")
    x.add_argument("--mode", choices=("solveur", "reseau"), default="solveur")
    x.add_argument("--tuteur", choices=("principal", "enonce"), default="principal")
    x.add_argument("--nom", default=None, help="le modèle du marcheur (mode reseau)")
    x.add_argument("--lam", type=float, default=1.0)
    x.add_argument("--budget", type=int, default=10_000)
    x.add_argument("--temps", type=float, default=90.0)
    x.add_argument("--jeu", default="mbpp-full")
    x.add_argument("--cote", default="test")
    x.add_argument("--limite", type=int, default=None)
    x.add_argument("--ouvriers", type=int, default=4)
    x.add_argument("--sortie", default=None)
    x.add_argument("--reprendre", action="store_true", help="garder les tâches déjà faites du fichier de résultats, refaire les autres")
    x.add_argument("--bornes", default="marcheur", choices=("marcheur", "c3"))
    x.add_argument("--lot", type=int, default=64, help="programmes partiels sortis de la file avant de passer les nouveaux au réseau")
    x.add_argument("--repli-places", type=float, default=0.0, help="C4c : part du repli des gabarits sur toutes les places (λ)")
    x.add_argument("--part-entiers", type=float, default=None, help="C4c : part des gabarits entiers dans la liste (C2 : 0,9)")
    x.add_argument("--dossier", default=None, help="dossier des mesures sous data/mesures (défaut : marcheur-code-c4b)")
    a = vars(p.parse_args())
    if a["commande"] == "rejuger":
        rejuger(Path(a["fichier"]), a["jeu"])
    else:
        lancer(a)


if __name__ == "__main__":
    main()
