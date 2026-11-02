"""P3-c, levier 2 (3 novembre 2026) : des traits sur les candidats de forme, que le réseau de P3-b ne voit pas.

À quoi ça sert : dans P3-b (`code_trous_formes`), quand la forme juste d'un trou est parmi les ≤ 28 formes proposées, le pilote la pointe une
fois sur deux ; 306 de ses 333 erreurs lues pointent une AUTRE forme du même fichier au même site. Exemple (networkx, `Graph.add_edges_from`,
`datadict = ⟨TROU⟩(v, self.edge_attr_dict_factory())`, retiré `self._adj[u].get`) : le pilote prend une forme plus petite du même site.
Le réseau voit chaque forme proposée comme un petit sous-arbre relié à la marque du trou, avec sa provenance et son rang ; il ne voit PAS :

- **la fréquence de la forme à ce site** dans le corpus d'entraînement (`TableDesSites` : au site `appel | argument`, `nom{lecture}` est
  vu des dizaines de milliers de fois, `f(x, "…")` 343 fois) — pour une forme du fichier, seule sa place dans le fichier est donnée ;
- **combien de fois la forme est écrite dans le fichier au même site** (la plus proche seule est posée) ;
- **si sa source occupe le même rang** (`argument#2` pour un trou `argument#2`) — la racine posée porte le rôle du trou, pas le sien ;
- **la succession (C0)** pour un trou qui est une instruction : combien de fois, dans le corpus d'entraînement, une instruction de cette
  forme courte suit l'instruction d'avant à cette place (`connaissance/successions.py`, sorte (c)). Exemple : après
  `affectation{cible:nom,valeur:appel}` dans `fonction.corps`, `si{condition:nom}` est compté n fois ;
- **le type (C1)**, quand il est connu : le type attendu à la place du trou (annotation de retour pour `return ⟨?⟩`, annotation du
  paramètre pour un argument d'un appel résolu) et le type que produit la source de la forme (`typage.Analyse.type_de`) : compatible ou
  non ; et pour une forme `nom`, s'il existe un nom visible de type compatible (le signe « nom compatible » de G2b, +7 à +11 points au
  cas 21).

Chaque trait est posé dans le calque comme une arête de la marque du trou vers la racine de la forme, de rôle `trait:<nom>` et de rang = la
valeur en seau (`seau_log` : 0 absent, 1 pour 1, 2 pour 2–3, 3 pour 4–7…). Le réseau est réentraîné avec ces arêtes (vocabulaire de P3-b +
les rôles `trait:*` à la fin : les ids de P3-b ne bougent pas, les démonstrations de P3-b se complètent sans être refaites, `completer`).

Ce module : le calcul des traits d'un trou (`Traits`), le diagnostic (un classement linéaire des candidats appris sur des trous de train
neufs : les traits départagent-ils mieux que le réseau seul ?), le complément des démonstrations et la boucle fermée avec traits.
"""

from __future__ import annotations

import argparse
import gzip
import json
import math
import pickle
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

RACINE_POC = Path(__file__).resolve().parent.parent
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from pilote.code_trous_formes import DOSSIER_P3B, MESURES, cle_de_site, formes_de_cible  # noqa: E402

DOSSIER_P3C = RACINE_POC / "data" / "jeux" / "pilote" / "trous-p3c"
SUCCESSIONS = RACINE_POC / "data" / "connaissance" / "successions"
BASES_C0 = ("stdlib", "tiers-1", "tiers-2", "tiers-3", "tiers-4", "commitpackft")
ROLES_DE_BLOC = ("corps", "sinon", "finalement")
MISE_EN_FORME = ("ligne_vide", "commentaire", "commentaire_de_fin")
ROLES_HORS_FORME = ("corps", "sinon", "finalement", "gestionnaire", "cas", "nom", "paramètre", "commentaire", "retour", "défaut", "dans")
DEBUT = "⟨début⟩"
NOMS_DES_TRAITS = ("table", "fichier", "même_rang", "succession", "succession2", "type", "nom_compatible")


def seau_log(n: float) -> int:
    """0 → 0 ; 1 → 1 ; 2–3 → 2 ; 4–7 → 3 ; … ; plafonné à 15."""
    return 0 if n <= 0 else min(15, 1 + int(math.log2(n)))


# ═══════════════════════════════ C0 : les comptes de successions d'instructions ═══════════════════════════════

_C0: dict | None = None


def comptes_c0() -> dict:
    """Les comptes de la sorte (c) de C0 (instruction après instruction), réunis sur les bases d'entraînement : {(ordre, contexte):
    Counter(forme courte)}. Lus une fois par processus (≈ 30 Mo de `pickle`)."""
    global _C0
    if _C0 is None:
        d: dict = defaultdict(Counter)
        for b in BASES_C0:
            chemin = SUCCESSIONS / f"comptes-{b}.pkl"
            if not chemin.exists():
                continue
            with open(chemin, "rb") as f:
                for (sorte, ordre, ctx), c in pickle.load(f).items():
                    if sorte == "c" and ordre in (1, 2):
                        d[(ordre, ctx)].update(c)
        _C0 = dict(d)
    return _C0


def forme_courte_arbre(N, x: int) -> str:
    """La forme courte de C0 d'une instruction de l'arbre de l'analyseur (`successions.Extracteur.forme`) : son type, puis `rôle:type` de
    chaque enfant direct hors blocs et hors noms de définition, deux enfants de suite identiques écrits une fois suivis de `+`.
    Exemple : `x = f(y)` → `affectation{cible:nom,valeur:appel}`."""
    morceaux: list[str] = []
    for r, e in N[x].parties:
        r = r.split("#")[0]
        if r in ROLES_HORS_FORME or N[e].type in MISE_EN_FORME:
            continue
        m = f"{r}:{N[e].type}"
        if morceaux and morceaux[-1].rstrip("+") == m:
            morceaux[-1] = m + "+"
        else:
            morceaux.append(m)
    return N[x].type + ("{" + ",".join(morceaux) + "}" if morceaux else "")


def forme_courte_squelette(sq: list[dict]) -> str:
    """La même forme courte, lue sur un squelette de forme (`squelette_vide` : type, rôle, enfants)."""
    morceaux: list[str] = []
    for e in sq[0]["enfants"]:
        r = sq[e]["rôle"].split("#")[0]
        if r in ROLES_HORS_FORME or sq[e]["type"] in MISE_EN_FORME:
            continue
        m = f"{r}:{sq[e]['type']}"
        if morceaux and morceaux[-1].rstrip("+") == m:
            morceaux[-1] = m + "+"
        else:
            morceaux.append(m)
    return sq[0]["type"] + ("{" + ",".join(morceaux) + "}" if morceaux else "")


def contexte_c0(ff, racine: int | None, role: str, type_parent: str) -> tuple[str, str] | None:
    """Les contextes d'ordre 2 et 1 de C0 pour un trou qui est une instruction : (forme d'avant-avant | forme d'avant | place, forme d'avant |
    place), lus dans le fichier réanalysé (le trou exclu). Rien si le trou n'est pas dans un bloc. Exemple : le trou `corps#3` d'une fonction
    dont les deux premières instructions sont `x = f(y)` et `if x:` → (`affectation{…}|si{…}|fonction.corps`, `si{…}|fonction.corps`)."""
    base, _, rang = role.partition("#")
    if base not in ROLES_DE_BLOC or ff is None or racine is None:
        return None
    N = ff.arbre.noeuds
    p = N[racine].parent
    if p is None:
        return None
    freres = [e for r, e in N[p].parties if r.split("#")[0] == base and N[e].type not in MISE_EN_FORME]
    if racine not in freres:
        return None
    k = freres.index(racine)
    f1 = forme_courte_arbre(N, freres[k - 1]) if k >= 1 else DEBUT
    f2 = forme_courte_arbre(N, freres[k - 2]) if k >= 2 else DEBUT
    place = f"{type_parent}.{base}"
    return f"{f2}|{f1}|{place}", f"{f1}|{place}"


# ═══════════════════════════════ les traits d'un trou ═══════════════════════════════

class Traits:
    """Le calcul des traits des candidats de forme d'un trou (voir l'en-tête). `de_trou(trou, ff, cands)` → une liste (une entrée par
    candidat) de {nom du trait: valeur en seau} ; un trait inconnu est absent. `c1` : un fournisseur de types (`TypesC1`), facultatif."""

    def __init__(self, table, c1=None):
        self.table, self.c1 = table, c1
        self.c0 = comptes_c0()
        self.par_site = {s: dict(v) for s, v in table.sites.items()}

    def de_trou(self, trou: dict, ff, cands: list[dict]) -> list[dict]:
        role = trou["trou"]["rôle"]
        site = cle_de_site(trou["trou"]["type_parent"], role)
        freq = self.par_site.get(site, {})
        racine, exclus = (ff.exclus_du_trou(trou["trou"]["début"], trou["trou"]["fin"], trou["trou"]["type"]) if ff is not None else (None, set()))
        # combien de nœuds du fichier ont chaque forme, au même site (hors trou)
        au_site: Counter = Counter()
        if ff is not None:
            for x, forme, k, taille, s, d, f, t in ff.noeuds:
                if s == site and x not in exclus:
                    au_site[forme] += 1
        ctx = contexte_c0(ff, racine, role, trou["trou"]["type_parent"])
        c2 = self.c0.get((2, ctx[0]), Counter()) if ctx else None
        c1_ = self.c0.get((1, ctx[1]), Counter()) if ctx else None
        types = self.c1.du_trou(trou, ff, racine, cands) if self.c1 is not None else None
        sortie = []
        for j, c in enumerate(cands):
            t = {"table": seau_log(freq.get(c["forme"], 0)), "fichier": seau_log(au_site.get(c["forme"], 0))}
            if c["x"] is not None and ff is not None:
                t["même_rang"] = 1 if ff.role_de.get(c["x"], "") == role else 2
            if ctx is not None:
                fc = forme_courte_squelette(c["squelette"])
                t["succession"] = seau_log(c1_.get(fc, 0))
                t["succession2"] = seau_log(c2.get(fc, 0))
            if types is not None:
                t.update(types[j])
            sortie.append(t)
        return sortie


# ═══════════════════════════════ les traits posés dans le calque ═══════════════════════════════

def roles_des_traits() -> list[str]:
    return [f"trait:{n}" for n in NOMS_DES_TRAITS]


def aretes_des_traits(v, marque: int, racines: list[int], traits: list[dict]) -> list[tuple[int, int, int, int]]:
    """Les arêtes (source, cible, id de rôle, rang) des traits, dans les deux sens (comme `CalqueDeTrou.aretes_tableau`) : de la marque vers
    la racine de chaque forme, rôle `trait:<nom>`, rang = la valeur (0 non posé)."""
    from pilote.code_trous import INVERSE, RANG_MAX
    sortie = []
    for k, t in zip(racines, traits):
        for nom, val in t.items():
            if val <= 0:
                continue
            g = min(int(val), RANG_MAX)
            sortie.append((marque, k, v.arete(f"trait:{nom}"), g))
            sortie.append((k, marque, v.arete(f"trait:{nom}{INVERSE}"), g))
    return sortie


def vocabulaire_p3c(regles):
    """Le vocabulaire de P3-b (`vocabulaire_p3b`) avec les rôles `trait:*` (et leurs inverses) ajoutés à la fin."""
    from pilote.code_trous import INVERSE
    from pilote.code_trous_formes import vocabulaire_p3b
    v = vocabulaire_p3b(regles)
    for r in roles_des_traits():
        v.ajouter(f"arête:{r}")
        v.ajouter(f"arête:{r}{INVERSE}")
    v.roles_d_arete = ["<inconnu>"] + [s for s in v.symboles if s.startswith("arête:")]
    v.index_d_arete = {s: k for k, s in enumerate(v.roles_d_arete)}
    return v


def monde_p3c(dossier: Path = DOSSIER_P3C, c1: bool = False):
    """Le monde de P3-b avec le vocabulaire de P3-c (écrit dans `dossier/vocabulaire.json`) et le calculateur de traits."""
    from pilote.code_trous_formes import monde_p3b
    m = monde_p3b()
    m.vocabulaire = vocabulaire_p3c(m.regles)
    chemin = Path(dossier) / "vocabulaire.json"
    if not chemin.exists():
        chemin.parent.mkdir(parents=True, exist_ok=True)
        inv = json.loads((DOSSIER_P3B / "vocabulaire.json").read_text(encoding="utf-8"))
        inv["symboles"] = m.vocabulaire.symboles
        chemin.write_text(json.dumps(inv, ensure_ascii=False), encoding="utf-8")
    m.traits = Traits(m.table_des_sites, TypesC1() if c1 else None)
    return m


# ═══════════════════════════════ C1 : le type attendu et le type produit ═══════════════════════════════

class TypesC1:
    """Les traits de type d'un trou, par C1 (`connaissance.typage`) : l'index (2,1 Go, ~70 s) est chargé une fois par processus ; chaque
    fichier est analysé une fois (`Analyse`, gardée pour les trous suivants du même fichier).

    Le type attendu à la place du trou :
    - `renvoi | valeur` : l'annotation de retour de la fonction (`-> Path` → {pathlib.Path}) ;
    - `appel | argument#k` : l'annotation du k-ième paramètre de la fonction appelée, quand C1 la résout (un appel `f(⟨?⟩)` de
      `def f(chemin: Path)`) ; une méthode liée saute `self`.
    Le type produit par un candidat : pour une forme du fichier, le type de sa source (`Analyse.type_de`) ; pour une forme de la table,
    celui que sa racine produit à coup sûr (`littéral {str}` → str, `comparaison` → bool, `liste` → list…).
    Traits : `type` = 1 compatible, 2 incompatible (absent si l'un des deux est inconnu) ; `nom_compatible`, pour une forme dont la racine
    est un `nom` : 1 si un nom lié avant le trou dans la fonction a un type compatible, 2 sinon (absent si le type attendu est inconnu).
    """

    PRODUITS = {"littéral:str": "builtins.str", "littéral:int": "builtins.int", "littéral:float": "builtins.float",
                "littéral:bool": "builtins.bool", "littéral:bytes": "builtins.bytes", "f-chaîne": "builtins.str", "comparaison": "builtins.bool",
                "liste": "builtins.list", "dictionnaire": "builtins.dict", "ensemble": "builtins.set", "tuple": "builtins.tuple",
                "opération_booléenne": None}

    def __init__(self):
        import warnings
        from connaissance import typage
        warnings.simplefilter("ignore")
        self.index = typage.construire_index(lambda s: None)
        self._fichier = None
        self._an = None
        self._fonctions: list = []

    def _analyse(self, trou: dict, ff):
        import ast
        from tuteurs.g2b_code_feuilles_suite import analyser_un_fichier
        cle_ = (trou["base"], trou["fichier"])
        if cle_ != self._fichier:
            self._fichier, self._an, self._fonctions = cle_, None, []
            try:
                self._an = analyser_un_fichier(self.index, trou["base"], trou["chemin"], ff.arbre.texte)
                pile = []

                def aller(n, pile_, classe):
                    for e in ast.iter_child_nodes(n):
                        if isinstance(e, (ast.FunctionDef, ast.AsyncFunctionDef)):
                            self._fonctions.append((self._an.etendue(e), e, pile_ + [e], classe))
                            aller(e, pile_ + [e], classe)
                        elif isinstance(e, ast.ClassDef):
                            q = f"{classe}.{e.name}" if classe else f"{self._an.module}.{e.name}"
                            aller(e, pile_, q if len(pile_) == 1 or classe else None)
                        else:
                            aller(e, pile_, classe)
                aller(self._an.arbre, [self._an.arbre], None)
                del pile
            except Exception:  # noqa: BLE001
                self._an = None
        return self._an

    def _fonction_du_trou(self, debut: int):
        meilleur = None
        for (d, f), fn, pile, classe in self._fonctions:
            if d <= debut < f and (meilleur is None or d >= meilleur[0][0]):
                meilleur = ((d, f), fn, pile, classe)
        return meilleur

    def _noeud_ast(self, debut: int, fin: int, fn):
        import ast
        for n in ast.walk(fn):
            if hasattr(n, "lineno") and isinstance(n, ast.expr):
                try:
                    if self._an.etendue(n) == (debut, fin):
                        return n
                except Exception:  # noqa: BLE001
                    continue
        return None

    def _attendu(self, trou: dict, ff, racine, fn, pile, classe) -> set[str]:
        import ast
        an, ix = self._an, self.index
        base = trou["trou"]["rôle"].split("#")[0]
        tp = trou["trou"]["type_parent"]
        try:
            if tp == "renvoi" and base == "valeur" and fn.returns is not None:
                t = set(ix.types_de(fn.returns, an.module, classe))
                return {x for x in t if not x.startswith("typing.")}
            if tp == "appel" and base == "argument" and racine is not None:
                N = ff.arbre.noeuds
                p = N[racine].parent
                appel = self._noeud_ast(N[p].debut, N[p].fin, fn) if p is not None else None
                if not isinstance(appel, ast.Call):
                    return set()
                r = an.appel(appel, pile, classe)
                if r.cible is None:
                    return set()
                s = ix.pointe(r.cible) if hasattr(ix, "pointe") else None
                noeud = next((x for x in getattr(s, "noeuds", []) if x is not None), None) if s is not None else None
                if not isinstance(noeud, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    return set()
                params = noeud.args.posonlyargs + noeud.args.args
                if s.classe and params and params[0].arg in ("self", "cls"):
                    params = params[1:]
                rang = int(trou["trou"]["rôle"].split("#")[1]) - 1 if "#" in trou["trou"]["rôle"] else 0
                if not (0 <= rang < len(params)) or params[rang].annotation is None:
                    return set()
                t = set(ix.types_de(params[rang].annotation, s.module, s.classe))
                return {x for x in t if not x.startswith("typing.")}
        except (RecursionError, Exception):  # noqa: BLE001
            return set()
        return set()

    def du_trou(self, trou: dict, ff, racine, cands: list[dict]) -> list[dict]:
        from tuteurs.g2b_code_feuilles_suite import compatible
        vide = [{} for _ in cands]
        if ff is None or self._analyse(trou, ff) is None:
            return vide
        loc = self._fonction_du_trou(trou["trou"]["début"])
        if loc is None:
            return vide
        _, fn, pile, classe = loc
        attendu = self._attendu(trou, ff, racine, fn, pile, classe)
        if not attendu or any(t not in self.index.classes for t in attendu):
            return vide
        an, ix = self._an, self.index
        N = ff.arbre.noeuds
        # nom compatible : un nom lié avant le trou dans la fonction (paramètre, affectation) dont le type est accepté
        nom_compat = 2
        try:
            for nom, liaisons in an.locaux(fn).items():
                for fin, sorte, noeud in liaisons:
                    if sorte == "param" and noeud.annotation is not None:
                        t = set(ix.types_de(noeud.annotation, an.module, classe))
                    elif sorte == "valeur" and fin <= (10**9, 0):
                        t = an.type_de(noeud, pile, classe)
                    else:
                        t = set()
                    if t and compatible(ix, t, attendu):
                        nom_compat = 1
                        break
                if nom_compat == 1:
                    break
        except RecursionError:
            nom_compat = 0
        sortie = []
        for c in cands:
            t: dict = {}
            produit: set[str] = set()
            if c["x"] is not None:
                n = self._noeud_ast(N[c["x"]].debut, N[c["x"]].fin, an.arbre)
                if n is not None:
                    try:
                        produit = an.type_de(n, pile, classe)
                    except RecursionError:
                        produit = set()
            else:
                r0 = c["squelette"][0]
                cle_ = r0["type"] + (f":{r0['attributs'].get('sorte')}" if r0["type"] == "littéral" else "")
                q = self.PRODUITS.get(cle_)
                produit = {q} if q else set()
            if produit:
                t["type"] = 1 if compatible(ix, produit, attendu) else 2
            if c["squelette"][0]["type"] == "nom" and nom_compat:
                t["nom_compatible"] = nom_compat
            sortie.append(t)
        return sortie


# ═══════════════════════════════ le diagnostic : les traits départagent-ils les formes ? ═══════════════════════════════

def _ouvrier_diagnostic(args) -> list[dict]:
    numeros, chemin_modele, c1 = args
    import torch
    torch.set_num_threads(1)
    from pilote.code_trous_formes import _spans_du_calque, ajouter_formes, calque_formes, candidats_de_forme, decision_de_forme
    from pilote.code_trous_reseau import Decodeur, charger_modele
    m = monde_p3c(c1=c1)
    m.vocabulaire = __import__("pilote.code_trous_formes", fromlist=["x"]).vocabulaire_p3b(m.regles)   # le réseau de P3-b
    reseau, _ = charger_modele(Path(chemin_modele), "cpu")
    rmax = reseau.config["roles_d_arete"] - 1
    trous = []
    for k in range(0, len(numeros), 512):
        trous += m.jeu.lire(numeros[k:k + 512])
    trous.sort(key=lambda t: (t["base"], t["fichier"]))
    sortie = []
    for t in trous:
        try:
            calque = calque_formes(m, t)
            ff = m.fichiers(t["base"], t["fichier"])
            cands = candidats_de_forme(t, ff, m.table_des_sites, m.regles)
            forme = formes_de_cible(t["cible"])[0]
            justes = [k for k, x in enumerate(cands) if x["forme"] == forme]
            c1_ = calque.cloner()
            racines = [l[0] for l in ajouter_formes(c1_, cands, ff, _spans_du_calque(calque))]
            dec = Decodeur(reseau, c1_.lignes(), c1_.aretes_tableau(), rmax, "cpu")
            d = decision_de_forme(m.vocabulaire, t["trou"]["rôle"], calque.marque, racines, [])
            s, _ = dec.scores(d["sorte"], d["contexte"], d["noeud"], d["candidats"])
            traits = m.traits.de_trou(t, ff, cands)
        except Exception as e:  # noqa: BLE001
            sortie.append({"numéro": int(t["numéro"]), "erreur": repr(e)[:160]})
            continue
        sortie.append({"numéro": int(t["numéro"]), "taille": int(t["trou"]["taille"]), "sorte": t["trou"]["sorte"], "justes": justes,
                       "scores": [round(float(x), 4) for x in s], "traits": traits,
                       "provenance": [c["provenance"] for c in cands], "rang": [c["rang"] for c in cands],
                       "même_site": [bool(c["même_site"]) for c in cands], "noeuds": [len(c["squelette"]) for c in cands]})
    return sortie


def diagnostic(cote: str, nombre: int, debut: int, chemin_modele: Path, ouvriers: int, nom: str, c1: bool = False, journal=print) -> Path:
    """Pour `nombre` trous (du dev, ou du train à partir du rang `debut` du tirage de P3-b : 300 000 et au-delà, des trous que le réseau
    n'a jamais vus), les scores du réseau de P3-b sur la décision « forme » et les traits de chaque candidat ; écrit `<nom>.jsonl.gz`."""
    import multiprocessing as mp
    from trous.jeu import JeuDeTrous
    jeu = JeuDeTrous()
    if cote == "train":
        numeros = jeu.selection("train", rang_max=3)
        np.random.RandomState(20261101).shuffle(numeros)
        numeros = numeros[debut:debut + nombre]
    else:
        numeros = jeu.selection(cote)[:nombre]
    parts = [numeros[k::ouvriers].tolist() for k in range(ouvriers)]
    t0 = time.perf_counter()
    with mp.get_context("spawn").Pool(ouvriers) as pool:
        r = [x for m in pool.map(_ouvrier_diagnostic, [(p, str(chemin_modele), c1) for p in parts if p]) for x in m]
    DOSSIER_P3C.mkdir(parents=True, exist_ok=True)
    chemin = DOSSIER_P3C / f"{nom}.jsonl.gz"
    with gzip.open(chemin, "wt", encoding="utf-8") as f:
        for x in r:
            f.write(json.dumps(x, ensure_ascii=False) + "\n")
    journal(f"{len(r)} trous, {sum('erreur' in x for x in r)} erreurs, {time.perf_counter() - t0:.0f} s → {chemin}")
    return chemin


def _matrice(enregs: list[dict], noms: tuple[str, ...]):
    """Pour chaque trou : (X [candidats + ⟨construire⟩ ; colonnes : score du réseau, chaque trait en une-parmi-16, indicateur ⟨construire⟩,
    indicateur « forme du fichier »], indices justes — les formes justes, ou ⟨construire⟩ si aucune n'est proposée —, forme juste proposée)."""
    sortie = []
    for e in enregs:
        if "erreur" in e:
            continue
        n = len(e["traits"])
        lignes = []
        for j in range(n + 1):
            v = [e["scores"][j]]
            for nom in noms:
                val = e["traits"][j].get(nom, 0) if j < n else 0
                une = [0.0] * 16
                une[min(int(val), 15)] = 1.0
                v += une
            v += [1.0 if j == n else 0.0, 1.0 if j < n and e["provenance"][j] == "fichier" else 0.0]
            lignes.append(v)
        sortie.append((np.array(lignes, np.float32), set(e["justes"]) or {n}, bool(e["justes"])))
    return sortie


def _apprendre(A, colonnes: list[int], d: int):
    import torch
    w = torch.zeros(d, requires_grad=True)
    with torch.no_grad():
        w[0] = 1.0
    garde = torch.zeros(d)
    garde[colonnes] = 1.0
    opt = torch.optim.LBFGS([w], max_iter=100, line_search_fn="strong_wolfe")
    X = [torch.tensor(x) for x, _, _ in A]
    J = [sorted(j) for _, j, _ in A]

    def perte():
        opt.zero_grad()
        ww = w * garde
        tot = 0.0
        for x, j in zip(X, J):
            s = x @ ww
            tot = tot - (torch.logsumexp(s[j], 0) - torch.logsumexp(s, 0))
        tot = tot / len(X) + 1e-3 * (ww[1:] ** 2).sum()
        tot.backward()
        return tot
    opt.step(perte)
    return (w * garde).detach().numpy()


def classement(train: Path, dev: Path, noms: tuple[str, ...] = NOMS_DES_TRAITS, journal=print) -> dict:
    """Un classement linéaire (logit conditionnel : softmax sur les candidats d'un trou, ⟨construire⟩ compris) appris sur des trous de train
    que le réseau n'a pas vus, mesuré au dev. Trois classements : le réseau seul ; le réseau recalé (son score mis à l'échelle, un biais sur
    ⟨construire⟩ et sur « forme du fichier ») ; le réseau recalé + les traits. Deux exactitudes : la décision « forme » juste sur tous les
    trous (la forme juste, ou ⟨construire⟩ quand aucune n'est proposée), et la forme juste pointée quand elle est proposée."""
    lire = lambda p: [json.loads(l) for l in gzip.open(p, "rt", encoding="utf-8")]  # noqa: E731
    A, B = _matrice(lire(train), noms), _matrice(lire(dev), noms)
    d = A[0][0].shape[1]
    base = [0, d - 2, d - 1]
    w0 = np.zeros(d, np.float32)
    w0[0] = 1.0
    w1 = _apprendre(A, base, d)
    w2 = _apprendre(A, list(range(d)), d)

    def exactitude(D, poids, seulement_proposees=False):
        D = [x for x in D if x[2]] if seulement_proposees else D
        ok = sum(int(int(np.argmax(x @ poids)) in j) for x, j, _ in D)
        return round(100 * ok / max(1, len(D)), 2)
    res = {"trous (train neuf / dev)": [len(A), len(B)], "traits": list(noms)}
    for nom, w in (("réseau seul", w0), ("réseau recalé", w1), ("réseau recalé + traits", w2)):
        res[nom] = {"dev : décision juste": exactitude(B, w), "dev : forme juste pointée si proposée": exactitude(B, w, True),
                    "train neuf : décision juste": exactitude(A, w), "train neuf : forme juste pointée si proposée": exactitude(A, w, True)}
    res["biais ⟨construire⟩ appris (recalé)"] = round(float(w1[d - 2]), 3)
    journal(json.dumps(res, ensure_ascii=False))
    return res


# ═══════════════════════════════ les traits des trous d'entraînement, à part, puis posés dans les démonstrations ═══════════════════════════════

def matrice_de_traits(traits: list[dict]) -> np.ndarray:
    """Les traits d'un trou en tableau [candidats, len(NOMS_DES_TRAITS)] (uint8, 0 = absent)."""
    m = np.zeros((len(traits), len(NOMS_DES_TRAITS)), np.uint8)
    for j, t in enumerate(traits):
        for k, nom in enumerate(NOMS_DES_TRAITS):
            m[j, k] = int(t.get(nom, 0))
    return m


def _ouvrier_calculer(args) -> str:
    numeros, chemin, c1 = args
    from pilote.code_trous_formes import candidats_de_forme
    m = monde_p3c(c1=c1)
    ordre = []
    for k in range(0, len(numeros), 2048):
        for t in m.jeu.lire(numeros[k:k + 2048]):
            ordre.append((t["base"], t["fichier"], t["numéro"]))
    ordre.sort()
    numeros_tries = [n for _, _, n in ordre]
    nums, decal, mats = [], [0], []
    for k in range(0, len(numeros_tries), 256):
        for t in m.jeu.lire(numeros_tries[k:k + 256]):
            try:
                ff = m.fichiers(t["base"], t["fichier"])
                cands = candidats_de_forme(t, ff, m.table_des_sites, m.regles)
                mat = matrice_de_traits(m.traits.de_trou(t, ff, cands))
            except Exception:  # noqa: BLE001
                continue
            nums.append(int(t["numéro"]))
            mats.append(mat)
            decal.append(decal[-1] + len(mat))
    np.savez_compressed(chemin, numeros=np.array(nums, np.int64), decalages=np.array(decal, np.int64),
                        traits=np.concatenate(mats) if mats else np.zeros((0, len(NOMS_DES_TRAITS)), np.uint8))
    return str(chemin)


def calculer(cote: str, nombre: int, debut: int, ouvriers: int, nom: str, c1: bool = False, rang_max: int | None = 3, journal=print) -> list[str]:
    """Les traits des candidats de forme de `nombre` trous du tirage de P3-b (`code_trous_formes.demonstrations` : mélangés à la graine
    20261101, à partir de `debut`) ; un fichier `<nom>-traits-<k>.npz` par ouvrier dans `trous-p3c/`. Pour le dev et le test : tous leurs
    trous, dans l'ordre."""
    import multiprocessing as mp
    from trous.jeu import JeuDeTrous
    monde_p3c()
    if cote == "train":
        numeros = tirage(debut, nombre, "≤3" if rang_max == 3 else ">3")
    else:
        numeros = JeuDeTrous().selection(cote)
    t0 = time.perf_counter()
    taches = [(numeros[k::ouvriers].tolist(), DOSSIER_P3C / f"{nom}-traits-{k}.npz", c1) for k in range(ouvriers)]
    with mp.get_context("spawn").Pool(ouvriers) as pool:
        r = pool.map(_ouvrier_calculer, taches)
    journal(f"traits de {len(numeros)} trous ({cote}, début {debut}) en {time.perf_counter() - t0:.0f} s → {r}")
    return r


def tirage(debut: int, nombre: int, rangs: str = "≤3") -> np.ndarray:
    """Les numéros des trous d'entraînement dans l'ordre du tirage de P3-b : « ≤3 » = les 444 700 trous de rang ≤ 3 (jusqu'à 3 trous par
    fonction) mélangés à la graine 20261101 — les 300 000 premiers sont ceux de P3-b ; « >3 » = les 569 346 trous de rang 4 à 7 (les
    trous supplémentaires des mêmes fonctions), mélangés à la même graine."""
    from trous.jeu import JeuDeTrous
    jeu = JeuDeTrous()
    if rangs == "≤3":
        numeros = jeu.selection("train", rang_max=3)
    else:
        n = jeu.selection("train")
        numeros = n[jeu.index["rang"][n] > 3]
    np.random.RandomState(20261101).shuffle(numeros)
    return numeros[debut:debut + nombre]


def demonstrations_volume(nom: str, debut: int, nombre: int, rangs: str, ouvriers: int, journal=print) -> dict:
    """Levier 1 : les démonstrations de P3-b (`code_trous_formes._ouvrier_demonstrations`, format compact, 5 Ko par trou) pour une tranche
    du tirage (`tirage`), écrites dans `trous-p3c/<nom>-<k>.npz`."""
    import multiprocessing as mp
    from pilote.code_trous_formes import _ouvrier_demonstrations, monde_p3b
    monde_p3b()
    numeros = tirage(debut, nombre, rangs)
    DOSSIER_P3C.mkdir(parents=True, exist_ok=True)
    taches = [(numeros[k::ouvriers].tolist(), DOSSIER_P3C / f"{nom}-{k}.npz") for k in range(ouvriers)]
    t0 = time.perf_counter()
    with mp.get_context("spawn").Pool(ouvriers) as pool:
        resultats = pool.map(_ouvrier_demonstrations, taches)
    total, exclus = Counter(), Counter()
    for r in resultats:
        total.update(r["comptes"])
        exclus.update(r["exclus"])
    resume = {"tranche": [debut, nombre, rangs], "demandés": int(len(numeros)), "fichiers": [r["chemin"] for r in resultats],
              "comptes": dict(total), "exclus": dict(exclus), "secondes": round(time.perf_counter() - t0, 1), "ouvriers": ouvriers}
    (DOSSIER_P3C / f"{nom}.resume.json").write_text(json.dumps(resume, ensure_ascii=False, indent=1), encoding="utf-8")
    journal(json.dumps(resume, ensure_ascii=False))
    return resume


def lire_traits(motif: str) -> dict[int, np.ndarray]:
    sortie = {}
    for f in sorted(DOSSIER_P3C.glob(motif)):
        z = np.load(f)
        nums, dec, tr = z["numeros"], z["decalages"], z["traits"]
        for i, n in enumerate(nums.tolist()):
            sortie[n] = tr[dec[i]:dec[i + 1]]
    return sortie


def completer(entree: Path, sortie: Path, traits: dict[int, np.ndarray], v) -> dict:
    """Réécrit un fichier de démonstrations de P3-b (scindées ou non) avec les arêtes de traits dans chaque pas 1 : les racines des formes
    sont les lignes de genre 5 portant le drapeau racine (posées dans l'ordre des candidats) ; un trou dont le nombre de racines ne
    correspond pas à ses traits garde ses arêtes (compté)."""
    from pilote.code_trous import C_DRAP, C_GENRE, D_RACINE, G_SQUELETTE, INVERSE, RANG_MAX
    from pilote.code_trous_formes import G_FORME
    z = dict(np.load(entree))
    n = len(z["phases"])
    ids = [(v.arete(f"trait:{nom}"), v.arete(f"trait:{nom}{INVERSE}")) for nom in NOMS_DES_TRAITS]
    morceaux, d = [], [0]
    comptes = Counter()
    for i in range(n):
        a = z["aretes"][z["d_aretes"][i]:z["d_aretes"][i + 1]]
        if z["phases"][i] == 1:
            comptes["pas 1"] += 1
            L = z["lignes"][z["d_lignes"][i]:z["d_lignes"][i + 1]]
            m = traits.get(int(z["trous"][i]))
            racines = np.flatnonzero((L[:, C_GENRE] == G_FORME) & ((L[:, C_DRAP] & D_RACINE) > 0))
            marque = np.flatnonzero((L[:, C_GENRE] == G_SQUELETTE) & ((L[:, C_DRAP] & D_RACINE) > 0))
            if m is None:
                comptes["sans traits"] += 1
            elif len(m) != len(racines) or not len(marque):
                comptes["racines ≠ traits"] += 1
            else:
                plus = []
                for j, k in enumerate(racines.tolist()):
                    for t, (ia, ib) in enumerate(ids):
                        val = int(m[j, t])
                        if val:
                            g = min(val, RANG_MAX)
                            plus.append((int(marque[0]), k, ia, g))
                            plus.append((k, int(marque[0]), ib, g))
                if plus:
                    a = np.concatenate([a, np.array(plus, np.int32)])
                comptes["pas 1 complétés"] += 1
                comptes["arêtes ajoutées"] += len(plus)
        morceaux.append(a)
        d.append(d[-1] + len(a))
    z["aretes"] = np.concatenate(morceaux).astype(np.int32)
    z["d_aretes"] = np.array(d, np.int64)
    np.savez_compressed(sortie, **z)
    return {"entrée": str(entree), **comptes}


def _ouvrier_completer(args):
    entree, sortie, motif = args
    from pilote.code_trous_formes import monde_p3b
    m = monde_p3b()
    return completer(Path(entree), Path(sortie), lire_traits(motif), vocabulaire_p3c(m.regles))


def completer_tout(noms: list[str], motif: str, ouvriers: int = 4, journal=print) -> list[dict]:
    """`trous-p3b/<nom>-k.npz` (ou `trous-p3c/`) → `trous-p3c/<nom>t-k.npz` (ex. `train-as-0` → `train-ast-0`), traits lus dans
    `trous-p3c/<motif>`."""
    import multiprocessing as mp
    taches = []
    for nom in noms:
        for f in sorted(DOSSIER_P3B.glob(f"{nom}-[0-9]*.npz")) + sorted(DOSSIER_P3C.glob(f"{nom}-[0-9]*.npz")):
            k = f.stem.rsplit("-", 1)[1]
            taches.append((str(f), str(DOSSIER_P3C / f"{nom}t-{k}.npz"), motif))
    with mp.get_context("spawn").Pool(min(ouvriers, len(taches))) as pool:
        r = pool.map(_ouvrier_completer, taches)
    journal(json.dumps(r, ensure_ascii=False, indent=1))
    return r


# ═══════════════════════════════ la boucle fermée avec traits ═══════════════════════════════

def poser_traits(monde):
    """Le crochet de `jouer_trou_formes` : les arêtes de traits de la marque vers chaque forme proposée, dans le calque du pas 1."""
    def crochet(c1, cands, racines, ff):
        t = monde.traits.de_trou(c1.trou, ff, cands)
        for k, tr in zip(racines, t):
            for nom, val in tr.items():
                if val > 0:
                    c1._arete(c1.marque, k, f"trait:{nom}", int(val))
    return crochet


def _ouvrier_mesure(args) -> list[dict]:
    chemin_modele, numeros, traits, c1 = args
    import torch
    torch.set_num_threads(1)
    from pilote.code_trous_formes import jouer_trou_formes
    from pilote.code_trous_mesurer import VARIANTES
    from pilote.code_trous_reseau import charger_modele
    monde = monde_p3c(c1=c1)
    reseau, _ = charger_modele(Path(chemin_modele), "cpu")
    roles_max = reseau.config["roles_d_arete"] - 1
    crochet = poser_traits(monde) if traits else None
    trous = []
    for k in range(0, len(numeros), 512):
        trous += monde.jeu.lire(numeros[k:k + 512])
    trous.sort(key=lambda t: (t["base"], t["fichier"]))
    sortie = []
    for trou in trous:
        try:
            r = jouer_trou_formes(monde, reseau, trou, roles_max, "cpu", True, True, apres_formes=crochet)
        except Exception as e:  # noqa: BLE001
            r = {"id": trou["id"], "sorte": trou["trou"]["sorte"], "taille": trou["trou"]["taille"], "base": trou["base"], "erreur": repr(e)[:200],
                 "reconstructible": trou["reconstructible"], "squelette juste": False, "squelette strict": False, "voie": "erreur",
                 "forme proposée": False, "témoin première forme": False,
                 "verdicts": {k: {"strict": False, "sans lettre libre": False, "feuilles justes": 0, "feuilles": 0, "par origine": {}} for k in VARIANTES},
                 "comptes": {}, "ms": {}}
        r["numéro"] = int(trou["numéro"])
        sortie.append(r)
    return sortie


def mesurer(chemin_modele: Path, cote: str, ouvriers: int = 4, nombre: int | None = None, nom: str | None = None, traits: bool = True,
            c1: bool = False, journal=print) -> dict:
    """La mesure de P3-b (`code_trous_formes.mesurer`, variante scindée, avec oracle) avec les traits posés dans le calque du pas 1 ; ajoute
    au résumé « forme juste pointée quand elle est proposée » (la voie forme ET le squelette juste, sur les trous dont la forme juste est
    parmi les candidats)."""
    import multiprocessing as mp
    from pilote.code_trous_formes import resumer_mesure
    from pilote.code_trous_mesurer import pourcent
    from trous.jeu import JeuDeTrous
    numeros = JeuDeTrous().selection(cote)
    if nombre:
        numeros = numeros[:nombre]
    parts = [numeros[k::ouvriers].tolist() for k in range(ouvriers)]
    t0 = time.perf_counter()
    with mp.get_context("spawn").Pool(ouvriers) as pool:
        morceaux = pool.map(_ouvrier_mesure, [(str(chemin_modele), p, traits, c1) for p in parts if p])
    resultats = sorted((r for m in morceaux for r in m), key=lambda r: r["numéro"])
    resume = resumer_mesure(resultats)
    proposees = [r for r in resultats if r["forme proposée"]]
    resume["forme juste pointée quand elle est proposée"] = pourcent(sum(r["voie"] == "forme" and r["squelette juste"] for r in proposees),
                                                                     len(proposees))
    resume["secondes"] = round(time.perf_counter() - t0, 1)
    resume["modèle"] = str(chemin_modele)
    resume["côté"] = cote
    resume["traits"] = traits
    nom = nom or f"pilote.trous-p3c-{Path(chemin_modele).stem.removeprefix('pilote-trous-p3c-')}.{cote}"
    MESURES.mkdir(parents=True, exist_ok=True)
    (MESURES / f"{nom}.json").write_text(json.dumps(resume, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    with gzip.open(MESURES / f"{nom}.trous.jsonl.gz", "wt", encoding="utf-8") as f:
        for r in resultats:
            f.write(json.dumps({k: v for k, v in r.items() if k != "squelette"}, ensure_ascii=False, default=str) + "\n")
    journal(json.dumps({k: v for k, v in resume.items() if k in ("tout", "voie du squelette", "squelette juste par voie", "forme juste proposée (plafond)",
                                                                  "forme juste pointée quand elle est proposée", "par tranche de taille", "secondes")},
                       ensure_ascii=False, indent=1, default=str))
    return resume


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sp = p.add_subparsers(dest="commande")
    d = sp.add_parser("diagnostic")
    d.add_argument("--cote", default="dev")
    d.add_argument("--nombre", type=int, default=2000)
    d.add_argument("--debut", type=int, default=300_000)
    d.add_argument("--modele", type=Path, default=RACINE_POC / "data" / "modeles" / "pilote-trous-p3b-g2m-300k-s.pt")
    d.add_argument("--ouvriers", type=int, default=4)
    d.add_argument("--nom", required=True)
    d.add_argument("--c1", action="store_true")
    c = sp.add_parser("classement")
    c.add_argument("--train", type=Path, required=True)
    c.add_argument("--dev", type=Path, required=True)
    c.add_argument("--traits", default=",".join(NOMS_DES_TRAITS))
    ca = sp.add_parser("calculer")
    ca.add_argument("--cote", default="train")
    ca.add_argument("--nombre", type=int, default=100_000)
    ca.add_argument("--debut", type=int, default=0)
    ca.add_argument("--ouvriers", type=int, default=4)
    ca.add_argument("--nom", required=True)
    ca.add_argument("--c1", action="store_true")
    ca.add_argument("--tous-rangs", action="store_true", help="le tirage sur tous les rangs (au-delà des 444 700 trous de rang ≤ 3)")
    co = sp.add_parser("completer")
    co.add_argument("noms", nargs="+")
    co.add_argument("--motif", required=True, help="fichiers de traits, ex. 'train-*-traits-*.npz'")
    co.add_argument("--ouvriers", type=int, default=4)
    me = sp.add_parser("mesurer")
    me.add_argument("--modele", type=Path, required=True)
    me.add_argument("--cote", default="dev")
    me.add_argument("--ouvriers", type=int, default=4)
    me.add_argument("--nombre", type=int, default=None)
    me.add_argument("--nom", default=None)
    me.add_argument("--sans-traits", action="store_true")
    me.add_argument("--c1", action="store_true")
    dv = sp.add_parser("demonstrations")
    dv.add_argument("--nom", required=True)
    dv.add_argument("--debut", type=int, required=True)
    dv.add_argument("--nombre", type=int, required=True)
    dv.add_argument("--rangs", default="≤3", choices=("≤3", ">3"))
    dv.add_argument("--ouvriers", type=int, default=4)
    a = p.parse_args()
    if a.commande == "demonstrations":
        demonstrations_volume(a.nom, a.debut, a.nombre, a.rangs, a.ouvriers)
    elif a.commande == "calculer":
        calculer(a.cote, a.nombre, a.debut, a.ouvriers, a.nom, a.c1, None if a.tous_rangs else 3)
    elif a.commande == "completer":
        completer_tout(a.noms, a.motif, a.ouvriers)
    elif a.commande == "mesurer":
        mesurer(a.modele, a.cote, a.ouvriers, a.nombre, a.nom, not a.sans_traits, a.c1)
    elif a.commande == "diagnostic":
        diagnostic(a.cote, a.nombre, a.debut, a.modele, a.ouvriers, a.nom, a.c1)
    elif a.commande == "classement":
        classement(a.train, a.dev, tuple(a.traits.split(",")))


if __name__ == "__main__":
    main()
