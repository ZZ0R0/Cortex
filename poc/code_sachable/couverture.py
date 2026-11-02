"""C2 : la couverture du code — la part des solutions de référence qu'on peut réécrire en ne prenant, à chaque choix, qu'une option
d'une liste de tuteur. L'équivalent, pour le code, des 76,8 % puis 91,8 % de faits écrits de 2Wiki : si le choix juste n'est pas dans
la liste, aucun réseau qui choisit dans la liste ne peut écrire la solution.

Définitions, sur un cas réel (MBPP test 11, `remove_Occ`, la solution de référence de 10 lignes) :
- un **pas** est une instruction de la solution (à toute profondeur de bloc ; la ligne `def remove_Occ(s,ch):` de la fonction d'entrée
  est donnée par la spécification et n'est pas un pas). `remove_Occ` compte 9 pas : `for`, `if`, `s = …`, `break`, `for`, `if`,
  `s = …`, `break`, `return s` ;
- un pas est fait de **choix** : la forme courte de l'instruction (liste de C0 : instruction suivante sachant les deux d'avant et la
  place) ; pour chaque expression directe de l'instruction, un gabarit entier (ou un étage puis un gabarit par trou) ; chaque feuille
  (nom lu, nom écrit, attribut, littéral, mot-clé) ; la fin de chaque bloc (`⟨fin⟩`, dans la liste de C0) ;
- un choix est **dans la liste à N** quand l'option de la référence est parmi les N premières de la liste du tuteur (`listes.Tuteurs`) ;
- une solution est **exprimable en au plus k pas à N** quand elle a au plus k pas et que TOUS ses choix sont dans la liste à N. Trois
  coupes : N = 5, N = 20, N = ∞ (n'importe où dans la liste).

Le jeu « sachable » est l'ensemble des tâches exprimables (à N = 20, et à N = ∞) : `data/connaissance/c2c3/sachable-<jeu>.json`.
"""

from __future__ import annotations

import ast
import json
import sys
import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parent.parent
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from code_sachable.gabarits import (_champs_expr, enfants_expression_d_instruction, etage, feuille, forme_courte,  # noqa: E402
                                    gabarit, place_du_bloc, type_schema)
from code_sachable.listes import DEBUT, FIN, ComptesDomaine, Portee, Tuteurs, Variable, ecrit, portee_du_contexte, rang  # noqa: E402

SORTIE = RACINE_POC / "data" / "connaissance" / "c2c3"
COUPES = (5, 20, 100, None)
SORTES = ("instruction", "fin de bloc", "gabarit", "nom lu", "nom écrit", "attribut", "littéral", "mot-clé", "opérateur augmenté",
          "module importé", "nom importé", "non pris en charge")


@dataclass
class Noeud:
    """Le choix de structure d'une expression : rang du gabarit entier, rang de l'étage, les enfants (si on passe par l'étage)."""
    site: str
    gabarit: str | None
    etage: str
    r_entier: int | None
    r_etage: int | None
    enfants: list = field(default_factory=list)

    def ok(self, n: int | None) -> bool:
        if _dans(self.r_entier, n):
            return True
        return _dans(self.r_etage, n) and all(c.ok(n) for c in self.enfants)

    def choix(self, n: int | None) -> int:
        if _dans(self.r_entier, n):
            return 1
        return 1 + sum(c.choix(n) for c in self.enfants)

    def manque(self, n: int | None):
        """Le premier nœud (ordre préfixe) dont ni le gabarit ni l'étage n'est dans la liste à n."""
        if _dans(self.r_entier, n):
            return None
        if not _dans(self.r_etage, n):
            return self
        for c in self.enfants:
            m = c.manque(n)
            if m is not None:
                return m
        return None


def _dans(r: int | None, n: int | None) -> bool:
    return r is not None and (n is None or r <= n)


class Mesureur:
    """Rejoue une solution de référence choix par choix et note le rang de chaque choix dans la liste de son tuteur."""

    def __init__(self, tuteurs: Tuteurs):
        self.T = tuteurs

    # --- une tâche ---

    def mesurer(self, tache: dict) -> dict:
        self.T.pour_tache(tache)
        self.evenements: list[tuple] = []        # (sorte, rang, détail, taille de la liste)
        self.structures: list[Noeud] = []
        self.k = 0
        self.spec = []
        for r in tache["litteraux"]:
            try:
                self.spec.append(ast.literal_eval(r))
            except (ValueError, SyntaxError, TypeError, MemoryError, RecursionError):
                pass
        arbre = ast.parse(tache["code"])
        entree = next((n for n in arbre.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == tache["entree"]), None)
        portee = Portee()
        if entree is not None:
            portee = portee.lier(Variable(entree.name, "global"))
        portee = portee_du_contexte(tache.get("setup", ""), portee, self.T)
        # le niveau du module : imports, fonctions d'aide, constantes (la fonction d'entrée est donnée)
        f2 = f1 = DEBUT
        for st in arbre.body:
            if st is entree:
                f2, f1 = f1, forme_courte(st)
                continue
            if isinstance(st, ast.Expr) and isinstance(st.value, ast.Constant) and isinstance(st.value.value, str):
                continue                                              # docstring de module
            portee = self.instruction(st, "fichier.corps", f2, f1, portee)
            f2, f1 = f1, forme_courte(st)
        if entree is not None:
            p = portee
            types = tache.get("types_parametres") or []
            elements = tache.get("types_elements") or []
            args = entree.args.posonlyargs + entree.args.args
            for i, a in enumerate(args):
                t, el = self.T.type_du_parametre(types[i] if i < len(types) else [], elements[i] if i < len(elements) else [])
                p = p.lier(Variable(a.arg, "paramètre", t, el))
            for a in (entree.args.vararg, entree.args.kwarg):
                if a is not None:
                    p = p.lier(Variable(a.arg, "paramètre"))
            corps = entree.body
            if corps and isinstance(corps[0], ast.Expr) and isinstance(corps[0].value, ast.Constant) and isinstance(corps[0].value.value, str):
                corps = corps[1:]                                     # la docstring fait partie de la spécification
            self.bloc(corps, "fonction.corps", p)
        else:
            self.ev("non pris en charge", None, "fonction d'entrée introuvable", 0)
        return self.resultat(tache)

    def resultat(self, tache: dict) -> dict:
        sortie = {"id": tache["id"], "jeu": tache["jeu"], "cote": tache["cote"], "pas": self.k, "exprimable": {}, "choix": {},
                  "manque": {}}
        for n in COUPES:
            cle = str(n) if n else "∞"
            manque = None
            for s, r, d, _ in self.evenements:
                if not _dans(r, n):
                    manque = (s, d, r)
                    break
            if manque is None:
                for st in self.structures:
                    m = st.manque(n)
                    if m is not None:
                        manque = ("gabarit", f"{m.site} : {m.gabarit or m.etage}", m.r_entier)
                        break
            sortie["exprimable"][cle] = manque is None
            sortie["manque"][cle] = manque
            sortie["choix"][cle] = len(self.evenements) + sum(st.choix(n) for st in self.structures)
        sortie["evenements"] = [(s, r, t) for s, r, _, t in self.evenements] + \
            [("gabarit", n.r_entier if n.r_entier is not None else None, 0) for n in self.structures]
        sortie["gabarits_entiers_au_premier_niveau"] = sum(_dans(n.r_entier, None) for n in self.structures)
        sortie["expressions"] = len(self.structures)
        return sortie

    def ev(self, sorte: str, r: int | None, detail: str, taille: int) -> None:
        self.evenements.append((sorte, r, detail, taille))

    # --- les instructions ---

    def bloc(self, instructions: list, place: str, portee: Portee) -> Portee:
        f2 = f1 = DEBUT
        for st in instructions:
            portee = self.instruction(st, place, f2, f1, portee)
            f2, f1 = f1, forme_courte(st)
        opts = self.T.instructions(f2, f1, place)
        self.ev("fin de bloc", rang(opts, FIN), f"{place} après {f1}", len(opts))
        return portee

    def instruction(self, st: ast.stmt, place: str, f2: str, f1: str, portee: Portee) -> Portee:
        T = self.T
        self.k += 1
        forme = forme_courte(st)
        opts = T.instructions(f2, f1, place)
        self.ev("instruction", rang(opts, forme), f"{place} : {forme}", len(opts))
        if isinstance(st, (ast.ClassDef, ast.Match, ast.AsyncFunctionDef, ast.AsyncFor, ast.AsyncWith)):
            self.ev("non pris en charge", None, type(st).__name__, 0)
            return portee
        if isinstance(st, ast.FunctionDef):
            self.ev("nom écrit", 1, "fonction neuve", 1)
            p = portee.lier(Variable(st.name, "global"))
            interieur = p
            for a in st.args.posonlyargs + st.args.args + st.args.kwonlyargs:
                self.ev("nom écrit", 1, "paramètre neuf", 1)
                interieur = interieur.lier(Variable(a.arg, "paramètre"))
            for d in st.args.defaults + [x for x in st.args.kw_defaults if x is not None]:
                self.expression(d, "arguments.defaults", None, portee)
            self.bloc(st.body, "fonction.corps", interieur)
            return p
        if isinstance(st, ast.Import):
            for a in st.names:
                o = T.modules()
                self.ev("module importé", rang(o, a.name), a.name, len(o))
                nom = a.asname or a.name.split(".")[0]
                portee = portee.lier(Variable(nom, "global", frozenset({"module:" + (a.name if a.asname else nom)})))
            return portee
        if isinstance(st, ast.ImportFrom):
            o = T.modules()
            self.ev("module importé", rang(o, "from:" + (st.module or "")), "from:" + (st.module or ""), len(o))
            for a in st.names:
                o2 = T.noms_importables(st.module or "")
                self.ev("nom importé", rang(o2, a.name), f"{st.module}.{a.name}", len(o2))
                q = f"{st.module}.{a.name}"
                types = frozenset({q}) if T.T.est_classe(q) else frozenset({"module:" + q})
                portee = portee.lier(Variable(a.asname or a.name, "global", types))
            return portee
        if isinstance(st, (ast.Global, ast.Nonlocal)):
            for nom in st.names:
                portee = portee.lier(Variable(nom, "local"))
            return portee
        enfants = enfants_expression_d_instruction(st)
        cls = type(st).__name__
        cibles = {"Assign": ("targets",), "AnnAssign": ("target",), "For": ("target",), "AugAssign": ("target",),
                  "With": ("items.optional_vars",), "Delete": ("targets",)}.get(cls, ())
        valeurs = [(c, e) for c, e in enfants if c not in cibles]
        ecritures = [(c, e) for c, e in enfants if c in cibles]
        for champ, e in valeurs:
            self.expression(e, f"{cls}.{champ}", T.racines_du_type(type_schema(e)), portee)
        if isinstance(st, ast.AugAssign):
            o = T.augmentees()
            self.ev("opérateur augmenté", rang(o, OPERATEUR_AUG[type(st.op)]), OPERATEUR_AUG[type(st.op)], len(o))
        for champ, e in ecritures:
            if isinstance(st, ast.AugAssign) and isinstance(e, ast.Name):
                o = T.noms(f"{cls}.{champ}", portee)
                self.ev("nom lu", rang(o, e.id), f"{cls}.{champ} : {e.id} (relu par +=)", len(o))
                self.structures.append(Noeud(f"{cls}.{champ}", "Name*", "Name*", 1, 1))
                continue
            self.expression(e, f"{cls}.{champ}", T.racines_du_type(type_schema(e)), portee)
        # les liaisons
        if isinstance(st, (ast.Assign, ast.AnnAssign)):
            valeur = st.value
            for c in (st.targets if isinstance(st, ast.Assign) else [st.target]):
                portee = self.lier_cible(c, valeur, portee)
        elif isinstance(st, ast.For):
            _, el = T.types_de(st.iter, portee)
            portee = self.lier_cible(st.target, None, portee, el)
        elif isinstance(st, ast.With):
            for it in st.items:
                if it.optional_vars is not None:
                    portee = self.lier_cible(it.optional_vars, it.context_expr, portee)
        for n in ast.walk(st):
            if isinstance(n, ast.NamedExpr) and isinstance(n.target, ast.Name):
                portee = portee.lier(Variable(n.target.id, "local", *T.types_de(n.value, portee)))
        # les blocs
        if isinstance(st, ast.Try) or (hasattr(ast, "TryStar") and isinstance(st, ast.TryStar)):
            portee = self.bloc(st.body, "essai.corps", portee)
            for h in st.handlers:
                if h.type is not None:
                    self.expression(h.type, "ExceptHandler.type", None, portee)
                p = portee.lier(Variable(h.name, "local")) if h.name else portee
                portee = self.bloc(h.body, "gestionnaire.corps", p)
            if st.orelse:
                portee = self.bloc(st.orelse, "essai.sinon", portee)
            if st.finalbody:
                portee = self.bloc(st.finalbody, "essai.finalement", portee)
            return portee
        for champ in ("body", "orelse", "finalbody"):
            b = getattr(st, champ, None)
            if b:
                portee = self.bloc(b, place_du_bloc(st, champ), portee)
        return portee

    def lier_cible(self, c: ast.AST, valeur: ast.AST | None, portee: Portee, elements=frozenset()) -> Portee:
        T = self.T
        if isinstance(c, ast.Name):
            if valeur is not None:
                t, el = T.types_de(valeur, portee)
                prod = ecrit(valeur.func) if isinstance(valeur, ast.Call) else None
                return portee.lier(Variable(c.id, "local", t, el, prod))
            return portee.lier(Variable(c.id, "local", elements, frozenset({"builtins.str"}) if "builtins.str" in elements else frozenset()))
        if isinstance(c, (ast.Tuple, ast.List)):
            for x in c.elts:
                portee = self.lier_cible(x.value if isinstance(x, ast.Starred) else x, None, portee)
        return portee

    # --- les expressions ---

    def expression(self, e: ast.AST, site: str, racines, portee: Portee) -> None:
        self.structures.append(self._structure(e, site, racines, portee))

    def _structure(self, e: ast.AST, site: str, racines, portee: Portee) -> Noeud:
        T = self.T
        opts = T.formes(site, racines)
        g = gabarit(e)
        et = etage(e)
        noeud = Noeud(site, g, et, rang(opts, g) if g else None, rang(opts, et))
        cls = type(e).__name__
        # les feuilles de ce nœud, et les enfants dans l'ordre d'évaluation (portée des compréhensions et des lambdas)
        if isinstance(e, ast.Name):
            if isinstance(e.ctx, ast.Load):
                o = T.noms(site, portee)
                self.ev("nom lu", rang(o, e.id), f"{site} : {e.id}", len(o))
            else:
                self.ev("nom écrit", 1, f"{site} : {e.id}", 1)
            return noeud
        if isinstance(e, ast.Constant):
            o = T.litteraux(feuille(e), self.spec)
            r = rang(o, repr(e.value))
            self.ev("littéral", r, f"{feuille(e)} {repr(e.value)[:40]}", len(o))
            return noeud
        if isinstance(e, (ast.ListComp, ast.SetComp, ast.GeneratorExp, ast.DictComp)):
            p = portee
            for i, gen in enumerate(e.generators):
                noeud.enfants.append(self._structure(gen.iter, "comprehension.iter", None, p))
                _, el = T.types_de(gen.iter, p)
                noeud.enfants.append(self._structure(gen.target, "comprehension.target", None, p))
                p = self.lier_cible(gen.target, None, p, el)
                for f in gen.ifs:
                    noeud.enfants.append(self._structure(f, "comprehension.ifs", None, p))
            if isinstance(e, ast.DictComp):
                noeud.enfants.append(self._structure(e.key, "DictComp.key", None, p))
                noeud.enfants.append(self._structure(e.value, "DictComp.value", None, p))
            else:
                noeud.enfants.append(self._structure(e.elt, f"{cls}.elt", None, p))
            return noeud
        if isinstance(e, ast.Lambda):
            p = portee
            for a in e.args.posonlyargs + e.args.args + e.args.kwonlyargs:
                self.ev("nom écrit", 1, "paramètre de lambda", 1)
                p = p.lier(Variable(a.arg, "paramètre"))
            noeud.enfants.append(self._structure(e.body, "Lambda.body", None, p))
            return noeud
        for champ, c in _champs_expr(e):
            if c is None:
                continue
            if isinstance(c, ast.keyword):
                if c.arg is not None:
                    appele = e.func.attr if isinstance(e.func, ast.Attribute) else e.func.id if isinstance(e.func, ast.Name) else "?"
                    o = T.mots_cles(appele)
                    self.ev("mot-clé", rang(o, c.arg), f"{appele}({c.arg}=…)", len(o))
            noeud.enfants.append(self._structure(c, f"{cls}.{champ}", None, portee))
        if isinstance(e, ast.Attribute):
            tv, _ = T.types_de(e.value, portee)
            o = T.attributs(e.value, portee, tv)
            self.ev("attribut", rang(o, e.attr), f".{e.attr} sur {'/'.join(sorted(tv)) or 'type inconnu'}", len(o))
        return noeud


OPERATEUR_AUG = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Div: "/", ast.FloorDiv: "//", ast.Mod: "%", ast.Pow: "**",
                 ast.LShift: "<<", ast.RShift: ">>", ast.BitOr: "|", ast.BitXor: "^", ast.BitAnd: "&", ast.MatMult: "@"}


# ═══════════════════════════════ l'agrégat ═══════════════════════════════

def agreger(resultats: list[dict]) -> dict:
    """La couverture par k et par coupe, les rangs par sorte de choix, ce qui manque quand ce n'est pas exprimable."""
    n = len(resultats)
    sortie: dict = {"tâches": n, "pas (médiane)": sorted(r["pas"] for r in resultats)[n // 2] if n else 0}
    par_k = {}
    for k in list(range(1, 9)) + [None]:
        cle = str(k) if k else "tous"
        par_k[cle] = {"au plus k pas": sum(1 for r in resultats if k is None or r["pas"] <= k) / n if n else 0}
        for c in ("5", "20", "100", "∞"):
            par_k[cle][f"exprimable à N = {c}"] = sum(1 for r in resultats if (k is None or r["pas"] <= k) and r["exprimable"][c]) / n if n else 0
    sortie["couverture par k"] = par_k
    rangs: dict[str, list] = defaultdict(list)
    tailles: dict[str, list] = defaultdict(list)
    for r in resultats:
        for s, rg, t in r["evenements"]:
            rangs[s].append(rg)
            if t:
                tailles[s].append(t)
    par_sorte = {}
    for s in SORTES:
        v = rangs.get(s, [])
        if not v:
            continue
        m = len(v)
        par_sorte[s] = {"choix": m, "top-1": sum(1 for x in v if x == 1) / m, "top-5": sum(1 for x in v if x and x <= 5) / m,
                        "top-20": sum(1 for x in v if x and x <= 20) / m, "dans la liste": sum(1 for x in v if x) / m,
                        "taille médiane de la liste": sorted(tailles[s])[len(tailles[s]) // 2] if tailles.get(s) else None}
    sortie["rangs par sorte"] = par_sorte
    for c in ("20", "∞"):
        manques = Counter(r["manque"][c][0] for r in resultats if not r["exprimable"][c])
        details = Counter(f"{r['manque'][c][0]} — {r['manque'][c][1]}" for r in resultats if not r["exprimable"][c])
        sortie[f"premier choix manquant à N = {c}"] = dict(manques.most_common())
        sortie[f"détails les plus fréquents à N = {c}"] = dict(details.most_common(25))
    choix = sorted(r["choix"]["20"] for r in resultats if r["exprimable"]["20"])
    sortie["choix par solution exprimable à N = 20 (médiane)"] = choix[len(choix) // 2] if choix else None
    return sortie


def main() -> None:
    import argparse
    from code_sachable.taches import appliquer_protocole, lire
    p = argparse.ArgumentParser()
    p.add_argument("--jeux", nargs="+", default=["mbpp-full", "mbpp-sanitized", "humaneval", "corpus-io"])
    p.add_argument("--protocole", default="A", choices=("A", "B"))
    args = p.parse_args()
    t0 = time.perf_counter()
    T = Tuteurs()
    print(f"tuteurs chargés en {time.perf_counter() - t0:.1f} s")
    domaine = ComptesDomaine([t["code"] for t in lire("mbpp-full") if t["cote"] == "train"])
    bilan = {}
    for variante in VARIANTES:
        regler(T, variante, domaine)
        bilan[variante] = {}
        for jeu in args.jeux:
            t1 = time.perf_counter()
            taches = [appliquer_protocole(t, args.protocole) for t in lire(jeu) if t.get("analysable") and t.get("reference_verte", True)]
            suffixe = "" if args.protocole == "A" else "-B"
            M = Mesureur(T)
            resultats = []
            for t in taches:
                try:
                    resultats.append(M.mesurer(t))
                except (SyntaxError, RecursionError) as e:
                    print(f"  {t['id']} : {type(e).__name__}")
            with (SORTIE / f"couverture-{variante}{suffixe}-{jeu}.jsonl").open("w", encoding="utf-8") as f:
                for r in resultats:
                    f.write(json.dumps(r, ensure_ascii=False) + "\n")
            groupes = {"tout": resultats}
            for c in sorted({r["cote"] for r in resultats}):
                groupes[c] = [r for r in resultats if r["cote"] == c]
            if jeu == "corpus-io":
                groupes["tenu à part"] = [r for r in resultats if r["cote"] != "train"]
            bilan[variante][jeu] = {g: agreger(v) for g, v in groupes.items()}
            sachable = {c: sorted(r["id"] for r in resultats if r["exprimable"][c]) for c in ("20", "100", "∞")}
            (SORTIE / f"sachable-{variante}{suffixe}-{jeu}.json").write_text(json.dumps(sachable, ensure_ascii=False, indent=0),
                                                                  encoding="utf-8")
            b = bilan[variante][jeu]["tout"]["couverture par k"]["tous"]
            print(f"{variante} / {jeu} : {len(resultats)} tâches en {time.perf_counter() - t1:.0f} s ; exprimables N = 5 / 20 / 100 / ∞ : "
                  + " / ".join(f"{b[f'exprimable à N = {c}']:.1%}" for c in ("5", "20", "100", "∞")))
    (SORTIE / ("couverture.bilan.json" if args.protocole == "A" else "couverture-B.bilan.json")).write_text(json.dumps(bilan, ensure_ascii=False, indent=1), encoding="utf-8")


VARIANTES = ("corpus", "corpus+demande", "corpus+demande+mbpp-train")


def regler(T: Tuteurs, variante: str, domaine: ComptesDomaine) -> None:
    """Les trois variantes des tuteurs : comptes du corpus seuls ; plus les mots de la demande ; plus les comptes de MBPP train."""
    T.avec_mots = "demande" in variante
    T.domaine = domaine if "mbpp-train" in variante else None
    T._cache.clear()


if __name__ == "__main__":
    main()
