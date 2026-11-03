"""C4 pas 1 : les démonstrations du marcheur sur le code — une solution de référence décomposée en suite de choix dans les listes des tuteurs.

À quoi ça sert : sur 2Wiki, le marcheur apprend par imitation de plus courts chemins vers la réponse connue. Ici la réponse connue est la
solution de référence d'une tâche (MBPP train) ; ce module la rejoue choix par choix dans l'environnement du marcheur (les listes des
tuteurs de C2 / C3, coupées plus large que celles du solveur) et note, à chaque choix, la liste offerte et le rang de l'option prise.

Cas réel (MBPP 12, `def sort_matrix(M):`, référence `result = sorted(M, key=sum)` puis `return result`) :
1. trou `instr` (début du corps) → l'option `affectation{cible:nom,valeur:appel}` ;
2. trou `expr` à `Assign.value` → le gabarit `Call(func=Name,args=Name,keywords=keyword(value=Name))` ;
3. trou `nom` à `Call.func` → `sorted` ; trou `nom` à `Call.args` → `M` ; trou `kw` → `key` ; trou `nom` à `keyword.value` → `sum` ;
4. trou `expr` à `Assign.targets` → `Name*`, puis trou `cible` → `v1` (une variable neuve : l'environnement nomme v1, v2… ; `result`
   de la référence devient `v1`) ;
5. trou `instr` → `renvoi{valeur:nom}`, trou `expr` → `Name`, trou `nom` → `v1` ; trou `instr` → `⟨fin⟩`.

Comment l'option de la référence est trouvée à chaque trou : l'état partiel est rendu en texte, les trous restant écrits `__hK__` (une
expression, une feuille, un attribut, un mot-clé) ou `__bK__` (la suite d'un bloc) ; ce texte est apparié à l'arbre de la référence,
nœud à nœud, les variables neuves (`v1`) appariées à un nom de la référence (`result`) une fois pour toutes. L'appariement donne, pour
chaque trou, le morceau de la référence qu'il doit produire : un sous-arbre (trou d'expression : son gabarit entier s'il est dans la
liste, sinon son étage), un nom, une chaîne (attribut, mot-clé), ou la suite des instructions d'un bloc (trou d'instruction : la forme
courte de la première, `⟨fin⟩` si la suite est vide). Le programme complet est ensuite exécuté dans le bac avec les tests : la
démonstration n'est gardée que s'il est vert.

Fichiers : `data/connaissance/c4/demonstrations-<jeu>-<côté>.jsonl` (une ligne par tâche : la spécification, le programme, et pour chaque
pas la sorte du trou, son site, le texte partiel avec le trou marqué, les options offertes avec leur log-score de tuteur, et l'indice de
l'option de la référence) ; `…​.bilan.json`.
"""

from __future__ import annotations

import ast
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parent.parent
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from code_sachable.couverture import OPERATEUR_AUG  # noqa: E402
from code_sachable.gabarits import etage, forme_courte, gabarit  # noqa: E402
from code_sachable.listes import DEBUT, FIN, ComptesDomaine, Tuteurs  # noqa: E402
from code_sachable.solveur import (INSTRUCTIONS_PRISES, NON_PRIS, PB, PH, SANS_EFFET, Constructeur, Etat, Solveur, Trou,  # noqa: E402
                                   analyser_forme, analyser_gabarit)
from tuteurs import Option  # noqa: E402

SORTIE = RACINE_POC / "data" / "connaissance" / "c4"
# les listes offertes au réseau : plus larges que celles du solveur (le réseau départage, le compte ne coupe plus)
COUPES_MARCHEUR = {"instr": 160, "expr": 128, "expr+": 400, "nom": 64, "attr": 96, "attr+": 192, "lit": 48, "kw": 32, "cible": 12,
                   "op": 13, "module": 96, "nom_importe": 96}
ETAGES_DANS_EXPR = 48          # dans une liste de gabarits, au plus 48 étages (le reste : gabarits entiers)
GENERATEURS_PAR_ETAGE = 3      # un étage de compréhension est offert avec ses 3 formes de générateur les plus comptées
COMPREHENSIONS = ("ListComp", "SetComp", "GeneratorExp", "DictComp")
PART_REPLI = 1e-3              # le score d'une option de repli (grammaire, `dir`) : 1 000 fois sous les options comptées
MODULES_SURS = frozenset({"math", "cmath", "re", "collections", "itertools", "functools", "heapq", "bisect", "string", "operator",
                          "statistics", "decimal", "fractions", "datetime", "calendar", "random", "sys", "copy", "array", "struct",
                          "textwrap", "unicodedata", "time", "numbers", "typing", "json", "binascii", "hashlib"})
PH_TOUT = re.compile(r"__h(\d+)__")
PB_LIGNE = re.compile(r"^(\s*)__b(\d+)__$")
FRAIS = re.compile(r"^[va]\d+$")
MARQUE_COURANTE, MARQUE_AUTRE, MARQUE_SUITE = "⟨?⟩", "⟨_⟩", "⟨…⟩"


# ═══════════════════════════════ l'environnement du marcheur ═══════════════════════════════

class ConstructeurMarcheur(Constructeur):
    """Le constructeur de gabarits du solveur, avec une borne d'étages imbriqués propre à l'instance (le solveur lit une constante du
    module : `ETAGES_MAX = 2`)."""

    etages_max = 3

    def construire(self, spec, site: str):
        if spec == "?":
            if self.profondeur_etage >= self.etages_max:
                raise ValueError("étages")
            h = self.id()
            self.trous.append(Trou("expr", h, site=site, profondeur=self.profondeur_etage + 1))
            return ast.Name(id=f"__h{h}__", ctx=ast.Load())
        return super().construire(spec, site)


class Environnement(Solveur):
    """L'environnement du marcheur : les états partiels et les trous du solveur de C3 (`Solveur.depart`, `appliquer`, `avancer`,
    `rendre`), avec des listes plus larges (`COUPES_MARCHEUR`) et des bornes plus hautes (12 instructions, 3 blocs imbriqués, 3
    étages). Le réseau choisit une option de `options(état)` ; `appliquer` puis `avancer` donnent l'état suivant.

    Exemple : `e = env.commencer(tache)` → `e.options` = [("affectation{cible:nom,valeur:appel}", −1,2, 1), …] au trou `instr` du début
    du corps ; `env.suivant(e, 0)` applique la première option."""

    def __init__(self, tuteurs: Tuteurs, coupes: dict | None = None, instr_max: int = 16, profondeur_max: int = 4,
                 etages_max: int = 8):
        super().__init__(tuteurs, "tuteurs", budget=0, temps_max=0)
        self.coupes = dict(coupes or COUPES_MARCHEUR)
        self.instr_max = instr_max
        self.profondeur_max = profondeur_max
        self.etages_max = etages_max

    # --- les listes ---

    def _options(self, e: Etat) -> list[tuple]:
        t = e.pile[0]
        T = self.T
        if t.sorte == "instr":
            cle = ("instr", t.f2, t.f1, t.place)
            if cle not in self._listes:
                garde = []
                for o in T.instructions(t.f2, t.f1, t.place):
                    if o.valeur == FIN:
                        garde.append((o, "fin"))
                        continue
                    typ, enfants = analyser_forme(o.valeur)
                    if typ not in INSTRUCTIONS_PRISES or any(plus for _, _, plus in enfants) or o.valeur in SANS_EFFET:
                        continue
                    if typ == "si":
                        p_sinon = T.G.si_avec_sinon.get(True, 1) / (sum(T.G.si_avec_sinon.values()) or 2)
                        garde.append((Option(o.valeur, o.score * (1 - p_sinon), o.source), "bloc"))
                        garde.append((Option(o.valeur + "+sinon", o.score * p_sinon, o.source), "bloc"))
                    else:
                        garde.append((o, "bloc" if typ in ("boucle_pour", "boucle_tant_que") else "simple"))
                garde.sort(key=lambda x: -x[0].score)
                self._listes[cle] = garde
            garde = []
            for o, genre in self._listes[cle]:
                if genre == "fin":
                    if t.f1 == DEBUT or (t.profondeur == 0 and not e.a_rendu):
                        continue
                elif e.instructions >= self.instr_max or (genre == "bloc" and t.profondeur >= self.profondeur_max):
                    continue
                garde.append(o)
                if len(garde) >= self.coupes["instr"]:
                    break
            return self._coupe("instr", garde)
        if t.sorte == "expr":
            cle = ("expr", t.site, t.racines, t.profondeur >= self.etages_max)
            if cle not in self._listes:
                entiers, etages = [], []
                for o in T.formes(t.site, t.racines):
                    est_etage = "étage" in o.source and "?" in o.valeur
                    if est_etage and len(etages) >= ETAGES_DANS_EXPR:
                        continue
                    if not est_etage and len(entiers) >= self.coupes["expr"] - ETAGES_DANS_EXPR:
                        continue
                    if self._constructible(o.valeur, t.profondeur):
                        (etages if est_etage else entiers).append(o)
                    if len(etages) >= ETAGES_DANS_EXPR and len(entiers) >= self.coupes["expr"] - ETAGES_DANS_EXPR:
                        break
                presents = {o.valeur for o in entiers + etages}
                repli = [Option(g, PART_REPLI * part, "grammaire:étage") for g, part in self._etages_globaux()
                         if g not in presents and (t.racines is None or _racine(g) in t.racines) and self._constructible(g, t.profondeur)]
                garde = sorted(entiers + self._developper(etages + repli), key=lambda o: (-o.score, o.valeur))
                self._listes[cle] = self._coupe("expr+", garde)
            return self._listes[cle]
        if t.sorte == "attr":
            recepteur = self._expr(self.rendre_expr(t.ref, e.remplis))
            types = T.types_de(recepteur, e.portee)[0] if recepteur is not None else frozenset()
            brut = T.attributs(recepteur, e.portee, types)[: self.coupes["attr"]]
            presents = {o.valeur for o in brut}
            extra = [Option(m, PART_REPLI / (1 + i), "dir") for i, m in enumerate(membres_par_dir(types)) if m not in presents]
            return self._coupe("attr+", brut + extra)
        if t.sorte == "nom_importe":
            # le solveur lit `remplis[ref]` comme une chaîne ; c'est un couple ("feuille", module)
            m = e.remplis.get(t.ref)
            return self._coupe("nom_importe", self.T.noms_importables(m[1] if isinstance(m, tuple) else str(m or "")))
        if t.sorte == "cible" and t.site == "comprehension.target":
            return self._coupe("cible", [Option(f"v{e.frais + 1}", 1.0, "neuf")])      # la variable d'une compréhension est neuve
        return super()._options(e)

    def _etages_globaux(self) -> list[tuple[str, float]]:
        """Le repli de la grammaire : les 200 étages les plus comptés du corpus, toutes places confondues (`BinOp[^](left=?,right=?)`
        est vu 150 fois, jamais à certaines places), avec leur part ; offerts à toute place où ils manquent, avec un score 1 000 fois
        plus bas que ceux de la place."""
        if not hasattr(self, "_globaux"):
            c = Counter()
            for table in self.T.G.etages.values():
                c.update(table)
            garde = [(g, n) for g, n in c.most_common() if not g.startswith(("comprehension(", "keyword"))][:200]
            total = sum(n for _, n in garde) or 1
            self._globaux = [(g, n / total) for g, n in garde]
        return self._globaux

    def _developper(self, etages: list[Option]) -> list[Option]:
        """Un étage dont un enfant n'est pas une expression n'est pas constructible tel quel : le générateur d'une compréhension
        (`ListComp(elt=?,generators=?)`) est offert avec sa forme fixée, parmi les 3 étages de générateur les plus comptés à la place
        `ListComp.generators` (`comprehension(target=?,iter=?)`, `…,ifs=?)`), score = produit ; un mot-clé d'appel (`keywords=?`) devient
        `keywords=keyword(value=?)` (le nom du mot-clé est un trou `kw`)."""
        sortie = []
        for o in etages:
            v = o.valeur.replace("keywords=?", "keywords=keyword(value=?)")
            cls = v.split("(", 1)[0]
            if cls not in COMPREHENSIONS or "generators=?" not in v:
                sortie.append(Option(v, o.score, o.source))
                continue
            gens = [g for g in self.T.formes(f"{cls}.generators") if g.valeur.startswith("comprehension(") and "?" in g.valeur
                    and "is_async" not in g.valeur][:GENERATEURS_PAR_ETAGE]
            total = sum(g.score for g in gens) or 1.0
            variantes = [(v, o.score)]
            for _ in range(v.count("generators=?")):
                variantes = [(x.replace("generators=?", "generators=" + g.valeur, 1), sc * g.score / total)
                             for x, sc in variantes for g in gens]
            sortie += [Option(x, sc, o.source) for x, sc in variantes]
        return sortie

    def _instruction(self, n: Etat, t: Trou, valeur: str) -> Etat | None:
        """Celle du solveur, plus l'affectation augmentée sur une cible qui n'est pas un nom (`d[k] += 1`) : la cible est un trou
        d'expression à la place `AugAssign.target`."""
        forme = valeur.removesuffix("+sinon")
        typ, enfants = analyser_forme(forme)
        roles = {r: ty for r, ty, _ in enfants}
        if not (typ == "affectation_augmentée" and roles.get("cible", "nom") != "nom" and "valeur" in roles):
            return super()._instruction(n, t, valeur)
        T = self.T
        n.prochain += 1
        hc = n.prochain
        n.prochain += 1
        ho = n.prochain
        n.prochain += 1
        hv = n.prochain
        trous = [Trou("expr", hc, site="AugAssign.target", racines=T.racines_du_type(roles["cible"])), Trou("op", ho),
                 Trou("expr", hv, site="AugAssign.value", racines=T.racines_du_type(roles["valeur"]))]
        n.prochain += 1
        suivant = Trou("instr", n.prochain, place=t.place, f2=t.f1, f1=forme, profondeur=t.profondeur)
        n.remplis[t.hid] = ("instr", [f"__h{hc}__ __h{ho}__= __h{hv}__"], n.prochain)
        n.instructions += 1
        n.pile = tuple(trous) + (suivant,) + n.pile
        return n

    def rendre_expr(self, texte: str, remplis: dict) -> str:
        """Le rendu du solveur, sans parenthèses autour d'une tranche (`a:b`) ni d'un argument étoilé (`*xs`) : `x[(a:b)]` et
        `f((*xs))` ne s'analysent pas."""
        def sub(m):
            h = int(m.group(1))
            r = remplis.get(h)
            if r is None:
                return m.group(0)
            kind, val = r[0], r[1]
            if kind == "feuille":            # un nombre négatif entre parenthèses ; un opérateur augmenté (`-`) tel quel
                return f"({val})" if re.match(r"-[\d.]", val) else val
            inner = self.rendre_expr(val, remplis)
            if re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*|__h\d+__", inner) or inner.startswith("*") or _tranche(inner):
                return inner
            return f"({inner})"
        return PH.sub(sub, texte)

    def _constructible(self, g: str, profondeur: int) -> bool:
        if any(x in g for x in NON_PRIS):
            return False
        return not (g.count("?") and profondeur >= self.etages_max)

    def _modele(self, valeur: str, site: str, profondeur: int):
        cle = ("m", valeur, site, profondeur)
        if cle not in self._parse:
            try:
                c = ConstructeurMarcheur(0, 0, profondeur)
                c.etages_max = self.etages_max
                noeud = c.construire(analyser_gabarit(valeur), site)
                self._parse[cle] = (ast.unparse(ast.fix_missing_locations(noeud)), tuple(c.trous), c.prochain, c.frais)
            except (ValueError, KeyError, AttributeError, TypeError, IndexError):
                self._parse[cle] = None
        return self._parse[cle]

    # --- le pas ---

    def commencer(self, tache: dict) -> Etat:
        e = self.avancer(self.depart(tache))
        e.options = self.options(e)
        return e

    def suivant(self, e: Etat, i: int) -> Etat | None:
        """L'état après l'option i du trou courant (None si elle ne se construit pas) ; ses options sont calculées."""
        valeur, logp, rg = e.options[i]
        n = self.appliquer(e, valeur, logp, rg, len(e.options))
        if n is None:
            return None
        n = self.avancer(n)
        n.options = self.options(n) if n.pile else []
        return n

    def programme(self, e: Etat) -> str | None:
        """Le texte du programme complet, normalisé par `ast` ; None s'il ne s'analyse pas."""
        try:
            return ast.unparse(ast.parse(self.rendre(e))) + "\n"
        except SyntaxError:
            return None

    # --- le rendu partiel ---

    def rendre_partiel(self, e: Etat, marques: bool = False) -> str:
        """Le programme partiel. Trous restants : `__hK__` (expression, feuille, attribut, mot-clé), `__bK__` (suite d'un bloc), `@=`
        (opérateur augmenté). Avec `marques` (le texte lu par le réseau) : le trou courant `⟨?⟩`, les autres `⟨_⟩`, la suite d'un
        bloc `⟨…⟩`."""
        t = self.tache
        lignes = [f"def {t['entree']}({', '.join(t['parametres'])}):"]

        def bloc(hid: int, indent: int):
            while hid is not None:
                if hid not in e.remplis:
                    lignes.append("    " * indent + f"__b{hid}__")
                    return
                r = e.remplis[hid]
                if r is None:
                    return
                _, modele, suivant = r
                for l in modele:
                    m = PB.match(l)
                    if m:
                        bloc(int(m.group(1)), indent + 1)
                    else:
                        texte = self.rendre_expr(l, e.remplis)
                        texte = re.sub(r" __h\d+__= ", " @= ", texte)
                        lignes.append("    " * indent + texte)
                hid = suivant

        bloc(0, 1)
        texte = "\n".join(lignes) + "\n"
        if not marques:
            return texte
        courant = e.pile[0].hid if e.pile else None
        sorte = e.pile[0].sorte if e.pile else None

        def h(m):
            return MARQUE_COURANTE if int(m.group(1)) == courant and sorte != "instr" else MARQUE_AUTRE

        def b(m):
            return m.group(1) + (MARQUE_COURANTE if int(m.group(2)) == courant and sorte == "instr" else MARQUE_SUITE)

        texte = "\n".join(PB_LIGNE.sub(b, l) for l in texte.split("\n"))
        texte = PH_TOUT.sub(h, texte)
        if sorte == "op":
            texte = texte.replace(" @= ", f" {MARQUE_COURANTE}= ")
        return texte


def _racine(g: str) -> str:
    for i, ch in enumerate(g):
        if ch in "*-[(:":
            return g[:i]
    return g


def membres_par_dir(types: frozenset) -> list[str]:
    """Les membres publics d'un module sûr de la bibliothèque standard (`module:cmath` → phase, polar…) ou d'un type natif
    (`natif:dict` → fromkeys…), lus par `dir` : la liste de C1 n'a pas de lien « membre de module »."""
    import builtins
    import importlib
    sortie = []
    for t in sorted(types):
        objet = None
        if t.startswith("module:") and t[7:].split(".")[0] in MODULES_SURS:
            try:
                objet = importlib.import_module(t[7:])
            except ImportError:
                objet = None
        elif t.startswith("natif:") and isinstance(getattr(builtins, t[6:], None), type):
            objet = getattr(builtins, t[6:])
        elif t.startswith("builtins.") and isinstance(getattr(builtins, t[9:], None), type):
            objet = getattr(builtins, t[9:])
        if objet is not None:
            sortie += [m for m in dir(objet) if not m.startswith("_") and m not in sortie]
    return sortie


def _tranche(texte: str) -> bool:
    """Vrai si le texte est une tranche (`a:b`, `::2`) : un `:` hors de toute parenthèse, et pas un lambda."""
    if texte.startswith("lambda"):
        return False
    profondeur = 0
    guillemet = None
    for c in texte:
        if guillemet:
            if c == guillemet:
                guillemet = None
            continue
        if c in "'\"":
            guillemet = c
        elif c in "([{":
            profondeur += 1
        elif c in ")]}":
            profondeur -= 1
        elif c == ":" and profondeur == 0:
            return True
    return False


def etage_du_marcheur(n: ast.AST) -> str:
    """L'étage d'un nœud tel que l'environnement l'offre : celui de `gabarits.etage`, la forme du générateur fixée pour une
    compréhension (`[f(x) for x in xs if x]` → `ListComp(elt=?,generators=comprehension(target=?,iter=?,ifs=?))`)."""
    texte = etage(n)
    if type(n).__name__ in COMPREHENSIONS:
        for g in n.generators:
            texte = texte.replace("generators=?", "generators=" + etage(g), 1)
    if isinstance(n, ast.Call):
        for k in n.keywords:
            texte = texte.replace("keywords=?", "keywords=" + etage(k), 1)
    return texte


# ═══════════════════════════════ l'appariement à la référence ═══════════════════════════════

class Appariement:
    """Apparie le programme partiel (texte rendu par `rendre_partiel`, analysé par `ast`) à la référence ; rend les liaisons des trous.

    `liaisons[K]` : le nœud ast de la référence pour le trou d'expression ou de feuille K, la chaîne pour un attribut / mot-clé / module,
    la liste des instructions restantes pour un trou de bloc ; `liaisons["op"]` : l'opérateur d'un `@=` ; `frais` : nom neuf → nom de la
    référence (`v1` → `result`)."""

    def __init__(self, proteges: set[str]):
        self.proteges = proteges
        self.liaisons: dict = {}
        self.frais: dict[str, str] = {}

    def _trou(self, nom) -> int | None:
        if isinstance(nom, str):
            m = PH_TOUT.fullmatch(nom)
            if m:
                return int(m.group(1))
        return None

    def _nom(self, p: str, r: str) -> bool:
        if FRAIS.match(p) and p not in self.proteges:
            if p in self.frais:
                return self.frais[p] == r
            if r in self.proteges:
                return False
            self.frais[p] = r
            return True
        return p == r

    def bloc(self, ps: list, rs: list) -> bool:
        for i, p in enumerate(ps):
            if isinstance(p, ast.Expr) and isinstance(p.value, ast.Name):
                m = re.fullmatch(r"__b(\d+)__", p.value.id)
                if m:
                    self.liaisons[int(m.group(1))] = rs[i:]
                    return True
            if i >= len(rs) or not self.noeud(p, rs[i]):
                return False
        return len(ps) == len(rs)

    def noeud(self, p, r) -> bool:
        if p is None or r is None:
            return p is r
        if isinstance(p, ast.Name):
            k = self._trou(p.id)
            if k is not None:
                if not isinstance(r, ast.expr):
                    return False
                self.liaisons[k] = r
                return True
            return isinstance(r, ast.Name) and self._nom(p.id, r.id)
        if type(p) is not type(r):
            return False
        if isinstance(p, ast.Constant):
            return type(p.value) is type(r.value) and p.value == r.value
        if isinstance(p, ast.arg):
            return self._nom(p.arg, r.arg)
        for champ in p._fields:
            if champ in ("ctx", "type_comment", "kind", "type_params", "level"):
                continue
            a, b = getattr(p, champ, None), getattr(r, champ, None)
            if isinstance(p, ast.AugAssign) and champ == "op" and isinstance(a, ast.MatMult):
                self.liaisons["op"] = b
                continue
            if isinstance(a, str) or isinstance(b, str):
                k = self._trou(a)
                if k is not None and isinstance(b, str):
                    self.liaisons[k] = b
                    continue
                if a != b:
                    return False
                continue
            if isinstance(a, list):
                if not isinstance(b, list):
                    return False
                if a and isinstance(a[0], ast.stmt) or (b and isinstance(b[0], ast.stmt)):
                    if not self.bloc(a, b):
                        return False
                    continue
                if len(a) != len(b) or not all(self.noeud(x, y) for x, y in zip(a, b)):
                    return False
                continue
            if isinstance(a, ast.AST):
                if not isinstance(b, ast.AST) or not self.noeud(a, b):
                    return False
                continue
            if isinstance(a, (ast.operator, ast.unaryop, ast.boolop, ast.cmpop)) or a is None or b is None:
                if type(a) is not type(b):
                    return False
                continue
            if a != b:
                return False
        return True


def corps_de_reference(tache: dict) -> tuple[list | None, str]:
    """Les instructions du corps de la fonction d'entrée, précédées des imports du module ; (None, raison) si la référence a autre chose
    au niveau du module (une fonction d'aide, une constante, une classe : l'environnement n'écrit que le corps de la fonction)."""
    try:
        arbre = ast.parse(tache["code"])
    except SyntaxError:
        return None, "syntaxe"
    entree, imports = None, []
    for st in arbre.body:
        if isinstance(st, ast.FunctionDef) and st.name == tache["entree"]:
            entree = st
        elif isinstance(st, (ast.Import, ast.ImportFrom)):
            if any(a.asname for a in st.names):
                return None, "import avec alias"
            imports.append(st)
        elif isinstance(st, ast.Expr) and isinstance(st.value, ast.Constant):
            continue
        else:
            return None, "niveau du module : " + type(st).__name__
    if entree is None:
        return None, "fonction d'entrée introuvable"
    corps = entree.body
    if corps and isinstance(corps[0], ast.Expr) and isinstance(corps[0].value, ast.Constant) and isinstance(corps[0].value.value, str):
        corps = corps[1:]
    return imports + corps, ""


def cible_du_trou(env: Environnement, e: Etat, app: Appariement) -> tuple[object, str]:
    """La valeur que le trou courant doit prendre pour rester sur la référence ; (None, raison) si elle n'est pas calculable."""
    t = e.pile[0]
    s = t.sorte
    lie = app.liaisons.get(t.hid) if s != "op" else app.liaisons.get("op")
    if s == "instr":
        if lie is None:
            return None, "bloc non apparié"
        if not lie:
            return FIN, ""
        st = lie[0]
        forme = forme_courte(st)
        if isinstance(st, ast.If) and st.orelse:
            forme += "+sinon"
        return forme, ""
    if s == "expr":
        if lie is None:
            return None, "expression non appariée"
        g = gabarit(lie)
        valeurs = {v for v, _, _ in e.options}
        if g and g in valeurs and env._modele(g, t.site, t.profondeur) is not None:
            return g, ""
        return etage_du_marcheur(lie), ""
    if s in ("nom", "nom_local"):
        if not isinstance(lie, ast.Name):
            return None, "nom non apparié"
        valeurs = [v for v, _, _ in e.options]
        frais = [v for v in valeurs if app.frais.get(v) == lie.id]
        if frais:
            ordre = [x.nom for x in reversed(e.portee.variables)]
            frais.sort(key=lambda v: ordre.index(v) if v in ordre else 10 ** 6)
            return frais[0], ""
        return lie.id, ""
    if s == "cible":
        if not isinstance(lie, ast.Name):
            return None, "cible non appariée"
        neuf = f"v{e.frais + 1}"
        if t.seulement_neuf or t.site in ("For.target", "comprehension.target"):
            return neuf, ""
        valeurs = [v for v, _, _ in e.options]
        frais = [v for v in valeurs if app.frais.get(v) == lie.id]
        if frais:
            ordre = [x.nom for x in reversed(e.portee.variables)]
            frais.sort(key=lambda v: ordre.index(v) if v in ordre else 10 ** 6)
            return frais[0], ""
        if lie.id in valeurs and not FRAIS.match(lie.id):
            return lie.id, ""
        return neuf, ""
    if s == "lit":
        if not isinstance(lie, ast.Constant):
            return None, "littéral non apparié"
        return repr(lie.value), ""
    if s == "op":
        if lie is None:
            return None, "opérateur non apparié"
        return OPERATEUR_AUG.get(type(lie)), ""
    if s in ("attr", "kw", "module", "module_from", "nom_importe"):
        if not isinstance(lie, str):
            return None, f"{s} non apparié"
        return lie, ""
    return None, f"sorte {s}"


def decomposer(env: Environnement, tache: dict, avec_texte: bool = True) -> dict:
    """Rejoue la référence de la tâche dans l'environnement. Rend {"ok", "raison", "sorte_manquante", "pas": [...], "programme"} ; un pas
    = {"sorte", "site", "texte" (programme partiel, trou marqué), "options": [[valeur, log-score du tuteur]], "cible": indice}."""
    corps, raison = corps_de_reference(tache)
    sortie = {"id": tache["id"], "ok": False, "raison": raison, "sorte_manquante": None, "pas": []}
    if corps is None:
        return sortie
    e = env.commencer(tache)
    # les paramètres : un nom neuf (v1) ne peut pas leur être apparié (l'environnement offre le paramètre lui-même) ; le nom de la
    # fonction et les globaux du contexte peuvent être masqués par une variable locale de la référence (`sorted_dict = {…}`)
    proteges = {v.nom for v in e.portee.variables if v.sorte == "paramètre"}
    for _ in range(400):
        if not e.pile:
            break
        partiel = env.rendre_partiel(e)
        try:
            p = ast.parse(partiel)
        except SyntaxError:
            sortie["raison"] = "partiel illisible"
            return sortie
        app = Appariement(proteges)
        if not app.bloc(p.body[0].body, corps):
            sortie["raison"] = "désaccord avec la référence"
            return sortie
        valeur, raison = cible_du_trou(env, e, app)
        t = e.pile[0]
        if valeur is None:
            sortie["raison"] = raison
            sortie["sorte_manquante"] = t.sorte
            return sortie
        valeurs = [v for v, _, _ in e.options]
        if t.sorte == "instr" and valeur != FIN and e.instructions >= env.instr_max:
            sortie["raison"] = f"borne de {env.instr_max} instructions"
            return sortie
        if t.sorte == "instr" and valeur != FIN and t.profondeur >= env.profondeur_max \
                and analyser_forme(valeur.removesuffix("+sinon"))[0] in ("si", "boucle_pour", "boucle_tant_que"):
            sortie["raison"] = f"borne de {env.profondeur_max} blocs imbriqués"
            return sortie
        if valeur not in valeurs:
            sortie["raison"] = f"absente de la liste : {t.sorte} {str(valeur)[:60]}"
            sortie["sorte_manquante"] = t.sorte
            sortie["valeur_manquante"] = str(valeur)[:200]
            return sortie
        i = valeurs.index(valeur)
        pas = {"sorte": t.sorte, "site": t.place if t.sorte == "instr" else t.site, "cible": i,
               "options": [[v, round(lp, 4)] for v, lp, _ in e.options]}
        if avec_texte:
            pas["texte"] = env.rendre_partiel(e, marques=True)
        sortie["pas"].append(pas)
        n = env.suivant(e, i)
        if n is None:
            sortie["raison"] = f"option non constructible : {t.sorte} {str(valeur)[:60]}"
            sortie["sorte_manquante"] = t.sorte
            return sortie
        e = n
    if e.pile:
        sortie["raison"] = "trop de pas"
        return sortie
    prog = env.programme(e)
    if prog is None:
        sortie["raison"] = "programme illisible"
        return sortie
    app = Appariement(proteges)
    if not app.bloc(ast.parse(prog).body[0].body, corps):
        sortie["raison"] = "programme final différent de la référence"
        return sortie
    sortie.update(ok=True, raison="", programme=prog)
    return sortie


# ═══════════════════════════════ le lancement ═══════════════════════════════

def specification(tache: dict) -> dict:
    """Ce que le réseau a le droit de lire (protocole A) : l'énoncé, la signature, les tests visibles, les littéraux."""
    return {"id": tache["id"], "jeu": tache["jeu"], "cote": tache["cote"], "enonce": tache.get("enonce", ""),
            "entree": tache["entree"], "parametres": tache["parametres"], "tests": tache["tests"],
            "tests_caches": tache.get("tests_caches") or [], "setup": tache.get("setup", ""), "litteraux": tache["litteraux"],
            "types_parametres": tache.get("types_parametres") or [], "types_elements": tache.get("types_elements") or [],
            "code": tache["code"]}


def tuteurs_principaux(sans: str | None = None) -> Tuteurs:
    """Les tuteurs de la variante principale de C2 (`corpus+demande+mbpp-train`) ; `sans` : les comptes de MBPP train refaits sans
    cette tâche (une démonstration de train ne doit pas lire sa propre solution dans les comptes)."""
    from code_sachable.taches import lire
    T = Tuteurs()
    T.avec_mots = True
    T.domaine = ComptesDomaine([t["code"] for t in lire("mbpp-full") if t["cote"] == "train" and t["id"] != sans])
    return T


INSTRUCTIONS_COURTES = 6       # le jeu « corpus-court » : au plus 6 instructions de premier niveau dans le corps


def taches_courtes_du_corpus(n_max: int = 15000, journal=print) -> Path:
    """Le jeu « corpus-court » : des fonctions courtes du côté train du corpus (bibliothèque standard, paquets tiers, CommitPackFT
    train), sans tests. Une tâche = la première phrase de la docstring comme énoncé, la signature, aucun test ; les imports du module
    comme contexte (`setup`). Ces démonstrations apprennent au réseau à écrire du code « comme le corpus » ; elles ne sont pas
    vérifiées par des tests (rejeu exact de la référence seulement).

    Exemple (`stdlib/posixpath.py::_get_sep`) : énoncé vide, `def _get_sep(path):`, corps `if isinstance(path, bytes): return b'/'
    else: return '/'`. Choix : fonctions de premier niveau d'un fichier qui n'est pas un test, sans décorateur, au moins un paramètre,
    au plus 6 instructions de premier niveau, sans `yield` ni définition imbriquée (`corpus_io.est_candidate`) ; tirage déterministe
    (empreinte de l'identifiant) de `n_max` fonctions."""
    import hashlib
    import takalaya as tk
    from code_sachable.corpus_io import BASES, est_candidate, est_fichier_de_test
    from code_sachable.gabarits import fichiers_de_train
    from code_sachable.taches import litteraux_et_types
    from connaissance.sources import BASES as DOSSIER_BASES
    candidates = []
    for base in BASES:
        a = tk.Archive.open(str(DOSSIER_BASES / f"code-{base}.rkyv"))
        for f in fichiers_de_train(base):
            if est_fichier_de_test(f["chemin"]):
                continue
            texte = a.source(f["calque"]) or ""
            try:
                arbre = ast.parse(texte)
            except (SyntaxError, ValueError, RecursionError, MemoryError):
                continue
            lignes = texte.splitlines()
            # le contexte : les imports du module, et un talon pour chaque nom défini au niveau du module (fonction, classe,
            # constante) — l'environnement les offre comme noms globaux, comme le préambule des tests de MBPP
            morceaux = []
            for st in arbre.body:
                if isinstance(st, (ast.Import, ast.ImportFrom)):
                    morceaux.append(ast.unparse(st))
                elif isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    morceaux.append(f"def {st.name}(*a, **k):\n    pass")
                elif isinstance(st, ast.ClassDef):
                    morceaux.append(f"class {st.name}:\n    pass")
                elif isinstance(st, (ast.Assign, ast.AnnAssign)):
                    for c in (st.targets if isinstance(st, ast.Assign) else [st.target]):
                        if isinstance(c, ast.Name):
                            morceaux.append(f"{c.id} = None")
            setup = "\n".join(morceaux)
            for n in arbre.body:
                if not est_candidate(n, lignes):
                    continue
                corps = n.body
                doc = ast.get_docstring(n) or ""
                if doc:
                    corps = corps[1:]
                if not corps or len(corps) > INSTRUCTIONS_COURTES:
                    continue
                ident = f"court/{base}/{f['chemin']}::{n.name}"
                candidates.append((hashlib.blake2b(ident.encode(), digest_size=8).hexdigest(), ident, n, doc, setup))
        journal(f"  {base} : {len(candidates)} candidates")
    candidates.sort(key=lambda x: (x[0], x[1]))
    chemin = SORTIE / "taches-corpus-court.jsonl"
    SORTIE.mkdir(parents=True, exist_ok=True)
    with chemin.open("w", encoding="utf-8") as g:
        for _, ident, n, doc, setup in candidates[:n_max]:
            enonce = doc.split("\n\n")[0].replace("\n", " ").strip()[:300]
            params = [a.arg for a in n.args.posonlyargs + n.args.args]
            if n.args.vararg:
                params.append("*" + n.args.vararg.arg)
            lit, _, _ = litteraux_et_types([], n.name, enonce)
            g.write(json.dumps({"id": ident, "jeu": "corpus-court", "cote": "train", "enonce": enonce, "entree": n.name,
                                "parametres": params, "code": ast.unparse(n), "tests": [], "tests_caches": [], "setup": setup,
                                "litteraux": [repr(v) for v in lit], "types_parametres": [], "types_elements": [], "analysable": True},
                               ensure_ascii=False) + "\n")
    journal(f"corpus-court : {len(candidates)} candidates, {min(n_max, len(candidates))} écrites → {chemin}")
    return chemin


def lancer(jeu: str, cotes: list[str], limite: int | None = None, verifier: bool = True, journal=print, part: str | None = None,
           tuteur: str = "principal") -> dict:
    """Décompose les références d'un jeu ; pour MBPP train, les comptes du domaine sont refaits sans la tâche (comme `--sans-la-tache`
    de C3). Vérifie chaque programme rejoué dans le bac avec les tests visibles et cachés. `part` = « k/n » : la k-ième tranche sur n
    (tâches k, k + n, …), écrite dans un fichier `.partk`. `tuteur` = « enonce » : les listes du tuteur de l'énoncé (C4 suite, levier
    1 ; la tâche n'est pas comptée pour elle-même), fichiers dans `data/connaissance/c4b/`."""
    from code_sachable.taches import lire
    if tuteur == "enonce":
        from code_sachable.enonce import SORTIE as SORTIE_C4B, environnement_enonce, tuteurs_enonce
        T = tuteurs_enonce()
        env = environnement_enonce(T)
        dossier = SORTIE_C4B
    else:
        T = tuteurs_principaux()
        env = Environnement(T)
        dossier = SORTIE
    codes_train = [(t["id"], t["code"]) for t in lire("mbpp-full") if t["cote"] == "train"]
    ids_train = {i for i, _ in codes_train}
    if jeu == "corpus-court":
        toutes = [json.loads(l) for l in (SORTIE / "taches-corpus-court.jsonl").open(encoding="utf-8")]
    else:
        toutes = lire(jeu)
    taches = [t for t in toutes if t["cote"] in cotes and t.get("analysable") and t.get("reference_verte", True)][:limite]
    nom = f"demonstrations-{jeu}-{'+'.join(cotes)}"
    if part:
        k, n = (int(x) for x in part.split("/"))
        taches = taches[k::n]
        nom += f".part{k}"
    dossier.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    resultats = []
    bac = None
    if verifier:
        from code_sachable.bac import Bac
        bac = Bac(delai=2.0)
    with (dossier / f"{nom}.jsonl").open("w", encoding="utf-8") as f:
        exclue = None                                   # la tâche dont la solution est retirée des comptes du domaine
        for k, t in enumerate(taches):
            voulue = t["id"] if t["id"] in ids_train else None
            if voulue != exclue:
                T.domaine = ComptesDomaine([c for i, c in codes_train if i != voulue])
                T._cache.clear()
                env._listes.clear()
                exclue = voulue
            try:
                d = decomposer(env, t)
            except (RecursionError, SyntaxError, ValueError, KeyError) as x:
                d = {"id": t["id"], "ok": False, "raison": f"{type(x).__name__}: {x}"[:120], "sorte_manquante": None, "pas": []}
            if d["ok"] and bac is not None and t["tests"]:
                (etat, exc), = bac.tester([d["programme"]], t["tests"], t.get("setup", ""))
                d["vert"] = etat == "vert"
                if not d["vert"]:
                    d["ok"] = False
                    d["raison"] = f"rouge aux tests : {exc}"
            if not d["ok"]:
                d["pas_faits"] = len(d["pas"])
                d["pas"] = []                     # un échec ne sert pas à l'imitation : ses listes ne sont pas gardées
            ligne = {**specification(t), **d}
            resultats.append(ligne)
            f.write(json.dumps(ligne, ensure_ascii=False) + "\n")
            if k % 50 == 49:
                journal(f"  {k + 1} / {len(taches)} : {sum(r['ok'] for r in resultats)} décomposées, {time.perf_counter() - t0:.0f} s")
    if bac is not None:
        bac._arreter()
    bilan = bilan_des_demonstrations(resultats)
    bilan["secondes"] = round(time.perf_counter() - t0, 1)
    (dossier / f"{nom}.bilan.json").write_text(json.dumps(bilan, ensure_ascii=False, indent=1), encoding="utf-8")
    journal(f"{nom} : {bilan['décomposées']} / {bilan['tâches']} en {bilan['secondes']} s")
    return bilan


def bilan_des_demonstrations(resultats: list[dict]) -> dict:
    ok = [r for r in resultats if r["ok"]]
    rangs: dict[str, list[int]] = {}
    tailles: dict[str, list[int]] = {}
    for r in ok:
        for p in r["pas"]:
            rangs.setdefault(p["sorte"], []).append(p["cible"] + 1)
            tailles.setdefault(p["sorte"], []).append(len(p["options"]))
    tous = sorted(x for v in rangs.values() for x in v)
    longueurs = sorted(len(r["pas"]) for r in ok)

    def med(v):
        return sorted(v)[len(v) // 2] if v else None

    return {
        "tâches": len(resultats), "décomposées": len(ok),
        "choix (médiane par tâche)": med(longueurs), "choix (total)": len(tous),
        "rang médian des choix": med(tous), "choix au rang 1": round(sum(1 for x in tous if x == 1) / max(1, len(tous)), 4),
        "par sorte": {s: {"choix": len(v), "rang médian": med(v), "rang 1": round(sum(1 for x in v if x == 1) / len(v), 4),
                          "top 5": round(sum(1 for x in v if x <= 5) / len(v), 4), "taille médiane": med(tailles[s])}
                      for s, v in sorted(rangs.items())},
        "échecs": dict(Counter((r["raison"].split(" :")[0] if r["raison"] else "?") for r in resultats if not r["ok"]).most_common()),
        "sorte manquante": dict(Counter(r.get("sorte_manquante") for r in resultats if not r["ok"] and r.get("sorte_manquante"))),
    }


def main() -> None:
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--jeu", default="mbpp-full")
    p.add_argument("--cotes", nargs="+", default=["train"])
    p.add_argument("--limite", type=int, default=None)
    p.add_argument("--sans-verifier", action="store_true")
    p.add_argument("--part", default=None, help="k/n : la k-ième tranche sur n")
    p.add_argument("--preparer-corpus-court", type=int, default=0, help="écrire d'abord taches-corpus-court.jsonl (n fonctions)")
    p.add_argument("--tuteur", default="principal", choices=("principal", "enonce"))
    a = p.parse_args()
    if a.preparer_corpus_court:
        taches_courtes_du_corpus(a.preparer_corpus_court)
        return
    print(json.dumps(lancer(a.jeu, a.cotes, a.limite, not a.sans_verifier, part=a.part, tuteur=a.tuteur), ensure_ascii=False,
                     indent=1))


if __name__ == "__main__":
    main()
