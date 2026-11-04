"""I5 de PLAN-RAISONNEMENT, partie 1 : écrire par lignes — des gabarits d'instruction entière offerts au trou d'instruction, À CÔTÉ de
la construction nœud par nœud, dans la même liste ; et le solveur I5 qui réunit les gabarits de ligne, la recherche par les valeurs d'I2
et les compositions d'effets (`compositions.py`).

À quoi ça sert : une solution de MBPP de deux lignes demande ~26 choix dans les listes des tuteurs (forme de l'instruction, gabarit de
chaque expression, chaque nom, chaque littéral) ; la recherche explose avec ce nombre. Un gabarit de ligne fixe d'un coup tous les choix de
structure d'une instruction (et de son bloc) déjà vue dans les solutions d'entraînement ; restent à choisir les noms et les littéraux.

Définitions, sur un cas réel (MBPP train, `get_ludic`, démonstration de C4) :
- la **dérivation** d'une instruction = la suite des choix du solveur qui l'écrivent, dans l'ordre de la pile : pour
  `for i in range(1, n + 1): ludics.append(i)`, ce sont `instr boucle_pour{cible:nom,source:appel}`, `expr Call(func=Name,args=…)`,
  `nom range`, `lit 1`, `nom n`, `lit 1`, `expr Name*`, `cible v2`, `instr instruction_expression{valeur:appel}`, `expr Call(func=
  Attribute(value=Name),args=Name)`, `nom v1`, `attr append`, `nom v2`, `instr ⟨fin⟩` (le bloc compris, jusqu'à sa fin) ;
- un **gabarit de ligne** = cette suite où chaque choix de STRUCTURE est fixé (forme, gabarit d'expression, attribut, mot-clé, opérateur,
  nom de la bibliothèque comme `range` ou `len`, littéral 0 / 1 / '' / True / False / None, fin de bloc) et chaque choix de VALEUR est un
  **trou** (nom local ou paramètre, variable écrite, autre littéral) : ci-dessus, `for ⟨cible⟩ in range(1, ⟨nom⟩ + 1): ⟨nom⟩.append(⟨nom⟩)`,
  14 choix dont 4 trous ;
- les gabarits sont comptés sur les démonstrations côté entraînement (MBPP train, fonctions du corpus côté train), à profondeur de bloc
  au plus 2 (une instruction, son bloc, le bloc d'une instruction de ce bloc) ; gardés quand ils viennent d'au moins 2 tâches et fixent au
  moins 2 choix en plus de la forme ;
- **dans la liste** (le système hybride) : au trou d'instruction de place p, la liste des options du tuteur (formes) reçoit en plus des
  options `ligne:<id>` ; le log-score d'un gabarit = log-score de sa forme dans la liste du tuteur (celui de l'énoncé) + λ_l · log P(gabarit
  | forme, place) (fréquence dans l'entraînement) ; les deux sortes d'options sont rangées ensemble. Choisir `ligne:<id>` applique la
  forme puis fixe les choix de structure suivants un à un (ils ne coûtent rien) ; aux trous, la liste ordinaire (noms visibles, littéraux
  de l'énoncé et des tests) ;
- **l'exécution** : la recherche d'I2 exécute chaque début de programme dès qu'une instruction du corps est complète ; une ligne posée par
  un gabarit l'est donc sur les entrées, et sa branche est rangée par l'écart de ses valeurs au but (λ · V) comme toute autre.

INTERFACE (stable, pour l'assemblage) :
- `solveur_i5(T, budget, temps_max, lignes=True, compositions=0, effets=0, lam_l=1.0, lignes_par_trou=8, **reglages_i2)` : un solveur
  (même `resoudre(tache, bac, tests)` qu'I2, même sortie) ; `lignes` : les gabarits de ligne ; `compositions=k` : les k premières
  compositions d'effets essayées d'abord comme `return …` (comptées dans le budget) ; `effets=k` : les propositions d'I1 d'abord.
- `gabarits_de_ligne()` : la table (chargée de `DONNEES/gabarits-lignes.json`, construite par `python -m code_sachable.lignes extraire`).
- Ligne de commande : `python -m code_sachable.lignes extraire` ; `… fumee --limite 20` (MBPP validation, I2 seul contre I5).
"""

from __future__ import annotations

import builtins
import json
import math
import time
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
DONNEES = RACINE / "data" / "raisonnement" / "i5-lignes-compositions"
DEMOS = RACINE / "data" / "connaissance" / "c4"
SOURCES = ("demonstrations-mbpp-full-train+validation+prompt+test.jsonl", "demonstrations-corpus-io-train+p3-dev+p3-test.jsonl",
           "demonstrations-corpus-court-train.part0.jsonl", "demonstrations-corpus-court-train.part1.jsonl",
           "demonstrations-corpus-court-train.part2.jsonl")
TROU = "⟨?⟩"
FIN = "⟨fin⟩"
PROFONDEUR_MAX = 2
CHOIX_MAX = 48
LITTERAUX_FIXES = {"0", "1", "''", '""', "True", "False", "None"}
SORTES_FIXES = {"instr", "expr", "attr", "kw", "op", "module", "module_from", "nom_importe"}
NOMS_FIXES = set(dir(builtins)) | {"math", "re", "collections", "itertools", "functools", "heapq", "bisect", "string", "operator",
                                   "statistics", "cmath", "copy", "sys"}


def entree_de_gabarit(sorte: str, valeur: str) -> tuple[str, str]:
    """Un choix de la dérivation devenu une entrée de gabarit : fixé `(sorte, valeur)` ou trou `(sorte, TROU)`.
    `("nom", "range")` → fixé ; `("nom", "v1")` → trou ; `("lit", "1")` → fixé ; `("lit", "3")` → trou ; `("cible", "v2")` → trou."""
    if sorte in SORTES_FIXES:
        return sorte, valeur
    if sorte == "nom" and valeur in NOMS_FIXES:
        return sorte, valeur
    if sorte == "lit" and valeur in LITTERAUX_FIXES:
        return sorte, valeur
    return sorte, TROU


def instructions_d_une_derivation(pas: list[tuple[str, str, str]]) -> list[tuple[int, int, int, str]]:
    """Les instructions d'une dérivation [(sorte, site, valeur)] : [(début, fin exclue, profondeur relative maximale, place)].

    Reconstruit la profondeur de chaque trou d'instruction comme la pile du solveur (`Solveur._instruction` : les trous d'expression,
    puis le bloc, puis le bloc `sinon`, puis l'instruction suivante du même bloc) ; une instruction de profondeur d s'étend de son choix
    au prochain trou d'instruction de profondeur ≤ d."""
    pile = [0]                       # profondeurs des trous d'instruction en attente, le prochain en tête
    prof = []                        # profondeur de chaque pas d'instruction (None pour les autres)
    for sorte, _site, v in pas:
        if sorte != "instr":
            prof.append(None)
            continue
        if not pile:
            prof.append(None)
            continue
        d = pile.pop(0)
        prof.append(d)
        if v == FIN:
            continue
        blocs = 0
        if v.startswith(("si{", "boucle_pour{", "boucle_tant_que{")):
            blocs = 2 if v.endswith("+sinon") else 1
        pile[0:0] = [d + 1] * blocs + [d]
    sortie = []
    for i, (sorte, site, v) in enumerate(pas):
        if sorte != "instr" or prof[i] is None or v == FIN:
            continue
        d = prof[i]
        j = i + 1
        dmax = d
        while j < len(pas) and not (prof[j] is not None and prof[j] <= d):
            if prof[j] is not None:
                dmax = max(dmax, prof[j])
            j += 1
        sortie.append((i, j, dmax - d, site))
    return sortie


def extraire(journal=print) -> dict:
    """Compte les gabarits de ligne sur les démonstrations côté entraînement ; écrit `DONNEES/gabarits-lignes.json` :
    {"gabarits": [{"id", "place", "forme", "entrees", "taches", "occurrences", "trous", "fixes"}], "formes": {place|forme: n}}."""
    occ: Counter = Counter()
    taches: dict = defaultdict(set)
    formes: Counter = Counter()
    vues = Counter()
    t0 = time.perf_counter()
    for nom in SOURCES:
        chemin = DEMOS / nom
        if not chemin.exists():
            continue
        for ligne in chemin.open(encoding="utf-8"):
            d = json.loads(ligne)
            if d.get("cote") not in ("train", "prompt") or not d.get("pas"):
                continue
            vues[nom] += 1
            pas = [(p["sorte"], p["site"], p["options"][p["cible"]][0]) for p in d["pas"]]
            for i, j, dp, place in instructions_d_une_derivation(pas):
                if j >= len(pas) and not d.get("ok"):
                    continue          # dérivation arrêtée par un choix absent des listes : la dernière instruction est incomplète
                formes[(place, pas[i][2])] += 1
                if dp > PROFONDEUR_MAX or j - i > CHOIX_MAX:
                    continue
                cle = (place, tuple(entree_de_gabarit(s, v) for s, _, v in pas[i:j]))
                occ[cle] += 1
                taches[cle].add(d["id"])
        journal(f"{nom} : {vues[nom]} démonstrations, {len(occ)} gabarits distincts, {time.perf_counter() - t0:.0f} s")
    gab = []
    for (place, entrees), n in occ.most_common():
        nt = len(taches[(place, entrees)])
        fixes = sum(1 for _, v in entrees[1:] if v != TROU)
        if nt < 2 or fixes < 2:
            continue
        gab.append({"id": len(gab), "place": place, "forme": entrees[0][1], "entrees": [list(e) for e in entrees], "taches": nt,
                    "occurrences": n, "trous": sum(1 for _, v in entrees if v == TROU), "fixes": fixes})
    sortie = {"gabarits": gab, "formes": {f"{p}|{f}": n for (p, f), n in formes.items()}, "demonstrations": dict(vues)}
    DONNEES.mkdir(parents=True, exist_ok=True)
    (DONNEES / "gabarits-lignes.json").write_text(json.dumps(sortie, ensure_ascii=False), encoding="utf-8")
    journal(f"{len(gab)} gabarits gardés (≥ 2 tâches, ≥ 2 choix fixés en plus de la forme)")
    return sortie


@dataclass
class GabaritsDeLigne:
    """La table lue dans le calque `lignes` de takalaya : par place, les gabarits (nœuds composés) rangés par log P(gabarit | forme,
    place) ; `par_forme[place][forme]` = ids des gabarits qui commencent par cette forme."""
    par_place: dict
    par_id: dict
    par_forme: dict

    def pour(self, place: str) -> list:
        return self.par_place.get(place, [])


_GAB: list = []
CHEMIN_BASE = DONNEES / "lignes.rkyv"


def ecrire_base(table: dict | None = None, chemin: Path = CHEMIN_BASE, journal=print) -> dict:
    """Range les gabarits de ligne dans takalaya (`lignes.rkyv`) : un gabarit = un NŒUD COMPOSÉ `gabarit_ligne{e00: choix, e01: choix…,
    place: place:<p>}` rangé dans le calque `lignes`, de compte = ses occurrences ; chaque entrée est elle-même un composé
    `choix{sorte: <sorte>, valeur: <valeur | ⟨?⟩>}` (le même choix, `nom range`, est un seul nœud partagé par tous les gabarits qui
    l'emploient) ; liens comptés `tâches` (nombre de tâches) et `forme_à_la_place` (instructions de cette forme à cette place, le
    dénominateur de P(gabarit | forme, place))."""
    import takalaya as tk
    d = table or json.loads((DONNEES / "gabarits-lignes.json").read_text(encoding="utf-8"))
    m = tk.Takalaya("en", structure=0, stats=1, nature=2, derived=3)
    schema = m.declare_schema("schéma:lignes")
    calque = m.create_calque(None, m.declare_type(schema, "lignes"), "lignes")
    roles_e = [m.declare_role(schema, f"e{i:02d}") for i in range(CHOIX_MAX)]
    r = {n: m.declare_role(schema, n) for n in ("sorte", "valeur", "place", "tâches", "forme_à_la_place")}
    tete_choix, tete_g = m.intern("choix"), m.intern("gabarit_ligne")
    notions: dict = {}

    def notion(t: str) -> int:
        if t not in notions:
            notions[t] = m.intern(t)
        return notions[t]

    choix: dict = {}
    for g in d["gabarits"]:
        parts = []
        for i, (s, v) in enumerate(g["entrees"]):
            if (s, v) not in choix:
                choix[(s, v)] = m.compound(tete_choix, [(r["sorte"], notion("sorte:" + s)), (r["valeur"], notion("valeur:" + v))], 1)[0]
            parts.append((roles_e[i], choix[(s, v)]))
        parts.append((r["place"], notion("place:" + g["place"])))
        n, _ = m.compound_in(calque, tete_g, parts, g["occurrences"])
        m.accumulate(n, r["tâches"], notion("tâches"), g["taches"])
        m.accumulate(n, r["forme_à_la_place"], notion("forme_à_la_place"),
                     d["formes"].get(f"{g['place']}|{g['forme']}", g["occurrences"]))
    chemin.parent.mkdir(parents=True, exist_ok=True)
    m.save(str(chemin))
    b = {"gabarits": len(d["gabarits"]), "choix distincts": len(choix), "octets": chemin.stat().st_size}
    journal(f"base takalaya des gabarits de ligne : {b}")
    return b


def gabarits_de_ligne(taches_min: int = 2, chemin: Path = CHEMIN_BASE) -> GabaritsDeLigne:
    """Les gabarits relus dans le calque `lignes` de takalaya (membres du calque, leurs parties ordonnées par rôle `e00`…, le compte du
    composé, les liens `tâches` et `forme_à_la_place`). L'id d'un gabarit est l'id de son nœud composé."""
    if _GAB:
        return _GAB[0]
    import takalaya as tk
    if not chemin.exists():
        ecrire_base(chemin=chemin)
    m = tk.Takalaya.load(str(chemin))
    calque = next(c for c in m.root_calques() if m.name(c) == "lignes")
    noms: dict = {}

    def nom(i: int) -> str:
        if i not in noms:
            noms[i] = m.name(i)
        return noms[i]

    choix: dict = {}
    par_place: dict = defaultdict(list)
    par_id: dict = {}
    for n in m.calque_members(calque, None):
        if nom(m.head(n)) != "gabarit_ligne":
            continue
        entrees, place = [], None
        for role, part in sorted(m.parts(n), key=lambda rp: nom(rp[0])):
            rn = nom(role)
            if rn == "place":
                place = nom(part).split(":", 1)[1]
            elif rn.startswith("e") and rn[1:].isdigit():
                if part not in choix:
                    sv = {nom(a): nom(b) for a, b in m.parts(part)}
                    choix[part] = (sv["sorte"].split(":", 1)[1], sv["valeur"].split(":", 1)[1])
                entrees.append(choix[part])
        liens = {nom(ro): c for ro, _, c in m.links_typed(n)}
        if place is None or liens.get("tâches", 0) < taches_min:
            continue
        occ = m.compound_count(n)
        g = {"id": n, "place": place, "forme": entrees[0][1], "entrees": entrees, "occurrences": occ, "taches": liens.get("tâches", 0),
             "trous": sum(1 for _, v in entrees if v == TROU), "fixes": sum(1 for _, v in entrees[1:] if v != TROU),
             "logcond": math.log(occ / max(liens.get("forme_à_la_place", occ), occ))}
        par_place[place].append(g)
        par_id[n] = g
    par_forme: dict = defaultdict(lambda: defaultdict(list))
    for p in par_place:
        par_place[p].sort(key=lambda g: -g["logcond"])
        for g in par_place[p]:
            par_forme[p][g["forme"]].append(g["id"])
    _GAB.append(GabaritsDeLigne(dict(par_place), par_id, {p: dict(v) for p, v in par_forme.items()}))
    return _GAB[0]


def couverture(cote: str = "validation") -> dict:
    """Combien d'instructions des références d'un côté de MBPP (dérivations de C4 ; jamais le côté qui a servi à compter) ont leur
    gabarit de ligne dans la table, et combien de choix il économise : choix de la dérivation − (1 + trous). Lecture seule."""
    G = gabarits_de_ligne()
    index = {(g["place"], tuple(g["entrees"])): g for gs in G.par_place.values() for g in gs}
    rang_place = {g["id"]: i + 1 for gs in G.par_place.values() for i, g in enumerate(gs)}
    n_ins = n_ok = 0
    eco = 0
    choix_tot = 0
    taches = Counter()
    rangs = []
    exemples = []
    for ligne in (DEMOS / SOURCES[0]).open(encoding="utf-8"):
        d = json.loads(ligne)
        if d.get("cote") != cote or not d.get("pas"):
            continue
        pas = [(p["sorte"], p["site"], p["options"][p["cible"]][0]) for p in d["pas"]]
        choix_tot += len(pas)
        for i, j, dp, place in instructions_d_une_derivation(pas):
            if j >= len(pas) and not d.get("ok"):
                continue
            n_ins += 1
            cle = (place, tuple(entree_de_gabarit(s, v) for s, _, v in pas[i:j]))
            g = index.get(cle)
            if g is None:
                continue
            n_ok += 1
            taches[d["id"]] += 1
            eco += (j - i) - (1 + g["trous"])
            rangs.append(rang_place[g["id"]])
            if len(exemples) < 5 and g["fixes"] >= 6:
                exemples.append((d["id"], g["id"], " ".join(v if v != TROU else "_" for _, v in g["entrees"])))
    rangs.sort()
    return {"côté": cote, "instructions": n_ins, "dont le gabarit est dans la table": n_ok, "tâches touchées": len(taches),
            "choix des dérivations": choix_tot, "choix économisés (si chaque gabarit est pris)": eco,
            "rang du gabarit dans sa place (médiane)": rangs[len(rangs) // 2] if rangs else None,
            "dans les 8 premiers de sa place": sum(1 for r in rangs if r <= 8), "exemples": exemples}


# ═══════════════════════════════ le solveur I5 ═══════════════════════════════

def _accorde(entree: tuple, sorte: str, valeur) -> bool:
    """Une entrée de gabarit accepte-t-elle ce choix ? `("nom", TROU)` accepte tout nom ; `("nom", "range")` seulement `range`."""
    return entree[0] == sorte and (entree[1] == TROU or entree[1] == valeur)


def solveur_i5(T, budget: int = 10_000, temps_max: float = 90.0, lignes: bool = True, compositions: int = 0, effets: int = 0,
               lam_l: float = 0.1, lignes_par_trou: int = 4, mu_l: float = 0.1, cooperation: bool = True, ordre_effets: str = "i1",
               **reglages_i2):
    """La recherche d'I2 (`recherche_valeurs.solveur_valeurs`, importée, non modifiée) où les gabarits de ligne et la construction
    nœud par nœud COOPÈRENT sur le même programme partiel, plus, avant la recherche, les compositions d'effets.

    La coopération (décision de l'utilisateur, 3 novembre 20 h 45), sur le cas `for v2 in range(1, n + 1): v1.append(v2)` :
    - chaque instruction en construction a son **niveau** : les gabarits encore compatibles avec les choix déjà posés dans cette
      instruction (un choix posé nœud par nœud — la forme `boucle_pour{…}`, le gabarit `Call(func=Name,…)`, le nom `range` — retire les
      gabarits dont l'entrée à cette position est fixée à autre chose ; un trou `⟨?⟩` accepte tout) ;
    - **score croisé d'une option de nœud** : p = (1 − μ) · p_tuteur + μ · W(gabarits compatibles avec ce choix) / W(gabarits compatibles
      avant), W = somme des occurrences ; le niveau pris est le plus extérieur dont il reste des gabarits (après `for ⟨x⟩ in ⟨L⟩:` posé
      nœud par nœud, au trou du corps, ce sont les gabarits de la boucle qui disent `instruction_expression{…}` puis `append`) ;
    - **score d'un gabarit** : log(λ_l · μ · occurrences / W(compatibles)) — il dépend des nœuds déjà posés ; il est offert à côté des
      options de nœud (`ligne:<id>@<position>`), à n'importe quel trou de structure de l'instruction, pas seulement au début ;
    - **gabarit retenu** : il pose son entrée à ce trou, puis fixe ses entrées de structure suivantes (une seule option chacune) ; à ses
      trous, la liste ordinaire des tuteurs (noms visibles, littéraux) — ses valeurs se posent nœud par nœud.
    `cooperation=False` : seulement les gabarits au début d'une instruction (la version du 3 novembre 20 h 30).
    `ordre_effets` (lot 2, 4 novembre 2026) : « i1 » (défaut, l'ordre de la passe du 4 novembre) = les propositions d'I1 puis les
    compositions ; « compositions » = les compositions d'abord, puis I1 (sur la validation, MBPP 518 : `math.isqrt(num)` d'I1, vert et
    faux, passait avant `math.sqrt(max(num, 0))` des compositions).
    Interface inchangée pour l'assemblage : `lignes`, `compositions`, `effets`, `lignes_par_trou`, `**reglages_i2`."""
    from dataclasses import dataclass as _dc, fields

    from code_sachable.compositions import propositions_de_retour
    from code_sachable.recherche_valeurs import EtatV, solveur_valeurs
    R = dict(reglages_i2)
    if compositions and not (effets or R.get("lam_e")):
        R["effets"] = 1                      # pour que la recherche d'I2 appelle `propositions_des_effets` (redéfinie ci-dessous)
    elif effets:
        R["effets"] = effets
    Base = type(solveur_valeurs(T, budget, temps_max, **R))
    G = gabarits_de_ligne() if lignes else None

    @_dc
    class EtatL(EtatV):
        force: tuple = ()        # les entrées restantes du gabarit retenu : (sorte, valeur fixée | TROU)
        niveaux: tuple = ()      # (profondeur, place, ids des gabarits compatibles, position) par instruction en construction

    class SolveurI5(Base):
        def depart(self, tache: dict):
            e = super().depart(tache)
            self._memo_lignes = {}
            return EtatL(**{f.name: getattr(e, f.name) for f in fields(e)})

        # --- les niveaux ---

        def _vivants(self, e, t) -> tuple:
            """Les niveaux encore ouverts au trou t : à un trou d'instruction de profondeur p, les instructions de profondeur ≥ p sont
            finies."""
            if t.sorte != "instr":
                return e.niveaux
            return tuple(nv for nv in e.niveaux if nv[0] < t.profondeur)

        def _niveau_actif(self, niveaux: tuple):
            for nv in niveaux:                       # le plus extérieur qui a encore des gabarits
                if nv[2]:
                    return nv
            return None

        def _nouveau(self, t):
            """Le niveau d'une instruction qui commence à ce trou : tous les gabarits de la place, position 0."""
            ids = tuple(i for g in G.pour(t.place) for i in (g["id"],))
            return (t.profondeur, t.place, ids, 0)

        # --- les options ---

        def options_valeurs(self, e) -> list:
            t = e.pile[0]
            if e.force:
                sorte, val = e.force[0]
                if sorte != t.sorte:
                    self.stats["lignes désaccordées"] += 1
                    return []
                if val != TROU:
                    return [(val, 0.0, 1)]
                return super().options_valeurs(e)
            opts = super().options_valeurs(e)
            if G is None or not opts:
                return opts
            if not cooperation:
                return self._au_debut(e, t, opts)
            vivants = self._vivants(e, t)
            niveaux = list(vivants)
            if t.sorte == "instr":
                niveaux.append(self._nouveau(t))
            actif = self._niveau_actif(tuple(niveaux))
            if actif is None:
                return opts
            _, _, ids, pos = actif
            # W par valeur à cette position, et les gabarits offerts (gardés par niveau : la même liste revient à chaque état)
            cle = (ids, pos, t.sorte)
            memo = self._memo_lignes.get(cle)
            if memo is None:
                W, trous, par_valeur, cands = 0.0, 0.0, defaultdict(float), []
                for i in ids:
                    g = G.par_id[i]
                    if pos >= len(g["entrees"]):
                        continue
                    s, v = g["entrees"][pos]
                    if s != t.sorte:
                        continue
                    W += g["occurrences"]
                    if v == TROU:
                        trous += g["occurrences"]
                    else:
                        par_valeur[v] += g["occurrences"]
                        if len(g["entrees"]) - pos >= 3:
                            cands.append((g["occurrences"], i))
                cands.sort(reverse=True)
                memo = (W, trous, dict(par_valeur), cands[:lignes_par_trou])
                if len(self._memo_lignes) > 200_000:
                    self._memo_lignes.clear()
                self._memo_lignes[cle] = memo
            W, trous, par_valeur, cands = memo
            if W <= 0:
                return opts
            nouvelles = []
            for o in opts:
                p_tut = math.exp(o[1])
                p = (1 - mu_l) * p_tut + mu_l * (par_valeur.get(o[0], 0.0) + trous) / W
                nouvelles.append((o[0], math.log(max(p, 1e-12))) + tuple(o[2:]))
            for occ, i in cands[:lignes_par_trou]:
                nouvelles.append((f"ligne:{i}@{pos}", math.log(max(lam_l * mu_l * occ / W, 1e-12)), 0))
                self.stats["lignes offertes"] += 1
            nouvelles.sort(key=lambda o: -o[1])
            return [(o[0], o[1], k + 1) + tuple(o[3:]) for k, o in enumerate(nouvelles)]

        def _au_debut(self, e, t, opts) -> list:
            if t.sorte != "instr":
                return opts
            gs = G.pour(t.place)
            lp_forme = {o[0]: o[1] for o in opts}
            plancher = min(o[1] for o in opts) - 1.0
            ajout = sorted(((f"ligne:{g['id']}@0", lp_forme.get(g["forme"], plancher) + lam_l * g["logcond"]) for g in gs),
                           key=lambda o: -o[1])[:lignes_par_trou]
            tout = [(o[0], o[1]) for o in opts] + ajout
            tout.sort(key=lambda o: -o[1])
            return [(v, lp, k + 1) for k, (v, lp) in enumerate(tout)]

        # --- l'application ---

        def appliquer(self, e, valeur, logp: float, rang_: int, n_options: int):
            t = e.pile[0]
            force_apres = None
            if isinstance(valeur, str) and valeur.startswith("ligne:"):
                i, pos = valeur[6:].split("@")
                g = G.par_id[int(i)]
                pos = int(pos)
                valeur_posee = g["entrees"][pos][1]
                n = super().appliquer(e, valeur_posee, logp, rang_, n_options)
                if n is None:
                    return None
                n.choix = n.choix[:-1] + (("ligne", valeur, rang_, n_options),) + n.choix[-1:]
                force_apres = tuple(g["entrees"][pos + 1:])
                self.stats["lignes posées"] += 1
                valeur = valeur_posee
            else:
                n = super().appliquer(e, valeur, logp, rang_, n_options)
                if n is None:
                    return None
            n.force = force_apres if force_apres is not None else (e.force[1:] if e.force else ())
            if G is not None:
                n.niveaux = self._avancer_niveaux(e, t, valeur)
            return n

        def _avancer_niveaux(self, e, t, valeur) -> tuple:
            vivants = self._vivants(e, t)
            sortie = []
            for prof, place, ids, pos in vivants:
                garde = tuple(i for i in ids if pos < len(G.par_id[i]["entrees"])
                              and _accorde(G.par_id[i]["entrees"][pos], t.sorte, valeur))
                if garde:
                    sortie.append((prof, place, garde, pos + 1))
            if t.sorte == "instr" and valeur != FIN:
                pf = G.par_forme.get(t.place, {}).get(valeur, [])
                sortie.append((t.profondeur, t.place, tuple(pf), 1))
            return tuple(sortie)

        def propositions_des_effets(self, tache: dict, bac) -> list[str]:
            i1 = super().propositions_des_effets(tache, bac)[:effets] if (effets or self.reglages.get("lam_e")) else []
            comp = []
            if compositions:
                try:
                    comp = propositions_de_retour(tache, bac, k=compositions)
                except Exception:  # noqa: BLE001 — une composition qui échoue n'arrête pas la recherche
                    self.stats["compositions en erreur"] += 1
                self.stats["programmes des compositions"] += len(comp)
            return comp + i1 if ordre_effets == "compositions" else i1 + comp

    return SolveurI5(T, "tuteurs", budget, temps_max)


# ═══════════════════════════════ la fumée (MBPP validation, ≤ 20 tâches) ═══════════════════════════════

def fumee(limite: int = 20, budget: int = 1000, temps: float = 30.0, configs: tuple = ("i2", "i5"), journal=None) -> dict:
    """I2 seul (λ = 4, λ_o = 4) contre I5 (gabarits de ligne + 5 compositions) sur les `limite` premières tâches de MBPP validation :
    premier vert, programmes essayés, juste au juge strict. Pas une mesure : une vérification que la pièce marche."""
    from code_sachable.bac import Bac
    from code_sachable.enonce import tuteurs_enonce
    from code_sachable.juge_strict import juger_strict, lire_oracle
    from code_sachable.recherche_valeurs import _borner_memoire, _taches, solveur_valeurs
    _borner_memoire()
    journal = journal or (lambda m: print(m, flush=True))
    taches = _taches("mbpp-full", "validation", limite)
    T = tuteurs_enonce()
    oracle = lire_oracle("mbpp-full")
    out = {}
    with Bac(delai=0.5) as bac:
        for nom in configs:
            s = (solveur_valeurs(T, budget, temps) if nom == "i2" else
                 solveur_i5(T, budget, temps, lignes="l" in nom or nom == "i5", compositions=5 if nom in ("i5", "i5c") else 0))
            lignes = []
            for t in taches:
                r = s.resoudre(t, bac, t["tests"])
                if r["resolu"] and t["id"] in oracle:
                    r["juste_strict"] = juger_strict(t, r["programme"], bac, oracle[t["id"]])["juste_strict"]
                lignes.append(r)
                journal(f"{nom} {t['id']} {'vert' if r['resolu'] else r['fin']} {r['essayes']} "
                        f"{'juste' if r.get('juste_strict') else ''} {r['secondes']} s {dict((k, v) for k, v in r['stats'].items() if 'ligne' in k or 'compo' in k)}")
            out[nom] = {"verts": sum(r["resolu"] for r in lignes), "justes strict": sum(bool(r.get("juste_strict")) for r in lignes),
                        "essayés (médiane des verts)": sorted(r["essayes"] for r in lignes if r["resolu"])[sum(r["resolu"] for r in lignes) // 2]
                        if any(r["resolu"] for r in lignes) else None,
                        "secondes": round(sum(r["secondes"] for r in lignes), 1),
                        "programmes": {r["id"]: r.get("programme") for r in lignes if r["resolu"]}}
    DONNEES.mkdir(parents=True, exist_ok=True)
    (DONNEES / f"fumee-validation-n{limite}-b{budget}-{'+'.join(configs)}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


def main() -> None:
    import argparse
    p = argparse.ArgumentParser()
    sous = p.add_subparsers(dest="commande", required=True)
    sous.add_parser("extraire")
    sous.add_parser("couverture")
    f = sous.add_parser("fumee")
    f.add_argument("--limite", type=int, default=20)
    f.add_argument("--budget", type=int, default=1000)
    f.add_argument("--temps", type=float, default=30.0)
    f.add_argument("--configs", default="i2,i5")
    a = p.parse_args()
    if a.commande == "extraire":
        extraire()
        ecrire_base()
    elif a.commande == "couverture":
        print(json.dumps(couverture("validation"), ensure_ascii=False, indent=1))
    else:
        r = fumee(a.limite, a.budget, a.temps, tuple(a.configs.split(",")))
        print(json.dumps({k: {x: y for x, y in v.items() if x != "programmes"} for k, v in r.items()}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
