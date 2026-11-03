"""C4 suite, levier 1 : le tuteur de structure qui lit l'énoncé — les mots de l'énoncé relèvent les options qu'ils annoncent.

À quoi ça sert : les tuteurs de C2 / C3 rangent chaque liste (instruction, gabarit, nom, attribut…) par les comptes du corpus et de MBPP
train, sans lire l'énoncé (sauf la règle « même début de mot » de la variante `demande`). C4 a montré que la structure (instruction et
gabarit) décide de la réussite et que ni le compte ni le réseau ne la départagent : le gabarit de la référence n'est dans les 20 premiers
que 79,7 % du temps. Ce module compte, sur des paires (énoncé, corps), quels **événements** du corps viennent avec quels **mots** de
l'énoncé, et multiplie le score de chaque option par ce que les mots de la tâche annoncent.

Les définitions, sur un cas réel (MBPP 12, « Write a function to sort a given matrix in ascending order according to the sum of its
rows. », `def sort_matrix(M):`, référence `result = sorted(M, key=sum)` / `return result`) :
- les **mots** de l'énoncé : ceux de la phrase et du nom de la fonction, en minuscules, réduits à leur racine par une coupe de suffixes
  (« sorted », « sorting », « sorts » → `sort` ; « reverse », « reversed » → `revers`) : {sort, matrix, ascend, accord, sum, row…} ;
- les **événements** d'un corps : une chaîne par chose que le corps contient et qu'une liste de tuteur offre — `i:` + la forme courte
  d'une instruction (`i:affectation{cible:nom,valeur:appel}`), `g:` + le gabarit entier ou l'étage d'une expression
  (`g:Call(func=Name,args=Name,keywords=keyword(value=Name))`, `g:Call(func=?,args=?,keywords=keyword(value=?))`), `n:` + un nom lu qui
  n'est ni un paramètre ni une variable locale (`n:sorted`, `n:sum`), `a:` + un attribut (`a:split`), `k:` + un mot-clé (`k:key`), `m:` +
  un module importé (`m:re`), `l:` + un petit littéral (`l:0`) ;
- les **comptes** : sur N documents (une tâche de MBPP train = un document ; une fonction du corpus avec docstring = un document), n(w)
  documents dont l'énoncé a le mot w, n(e) dont le corps a l'événement e, n(w, e) les deux ;
- le **relèvement** d'un événement e pour une tâche de mots W : Σ_{w ∈ W} max(plancher, log[(n(w, e) + α·p(e)) / ((n(w) + α)·p(e))]),
  avec p(e) = (n(e) + 1) / (N + 2) : le log du rapport entre P(e | w), lissée vers p(e) avec la force α, et p(e). Un mot qui n'apprend
  rien (« write » est dans tous les énoncés de MBPP) donne 0 ; « sort » donne à `n:sorted` un rapport élevé (sur MBPP train, les
  énoncés qui disent « sort » ont `sorted` dans leur corps bien plus souvent que les autres). Seuls les événements vus dans au moins
  `MIN_DOCS` documents sont relevés (un paramètre, une variable neuve, `⟨fin⟩` : 0) ;
- le **tuteur de l'énoncé** (`TuteursEnonce`) : les listes des tuteurs de C2, chaque score multiplié par exp(β_d · relèvement sur MBPP
  train + β_c · relèvement sur les docstrings du corpus), puis rangées de nouveau. β_d, β_c, α et le plancher sont réglés sur MBPP
  validation (`regler`). Une tâche de MBPP train n'est jamais comptée pour elle-même (son document est retiré des comptes quand ses
  listes sont faites : `exclure`).
"""

from __future__ import annotations

import ast
import json
import math
import pickle
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parent.parent
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from code_sachable.gabarits import enfants_expression_d_instruction, etage, forme_courte, gabarit  # noqa: E402
from code_sachable.listes import FIN, ComptesDomaine, Tuteurs  # noqa: E402
from tuteurs import Option  # noqa: E402

SORTIE = RACINE_POC / "data" / "connaissance" / "c4b"
MIN_DOCS = 2
MOTS_GRAMMATICAUX = frozenset({"the", "and", "for", "with", "that", "this", "from", "are", "into", "its", "was", "were", "has", "have",
                               "had", "will", "can", "may", "not", "but", "all", "any", "one", "use", "using", "used", "which", "who",
                               "whom", "whose", "when", "where", "how", "what", "there", "their", "them", "then", "than", "these",
                               "those", "such", "also", "only", "each", "other", "some", "our", "your", "you", "they", "his", "her",
                               "she", "him", "itself", "should", "would", "could", "must", "does", "did", "doing", "been", "being",
                               "about", "above", "after", "again", "against", "before", "below", "between", "both", "during",
                               "further", "here", "more", "most", "own", "same", "too", "very", "just", "over", "under", "until",
                               "while", "via", "per", "etc", "given", "write", "function", "python", "program"})
SUFFIXES = ("ations", "ation", "ings", "ing", "edly", "ies", "ed", "es", "ly", "s")
LITTERAL_MAX = 8                 # un littéral est un événement si son repr a au plus 8 caractères


# ═══════════════════════════════ les mots et les événements ═══════════════════════════════

def raciner(m: str) -> str:
    """Une coupe de suffixes, sans dictionnaire : « sorting » → sort, « counts » → count, « reversed » → revers, « reverse » → revers,
    « vowels » → vowel, « occurrences » → occurrenc (et « occurrence » → occurrenc). Le mot garde au moins 3 lettres."""
    for s in SUFFIXES:
        if m.endswith(s) and len(m) - len(s) >= 3:
            m = m[: -len(s)] + ("y" if s == "ies" else "")
            break
    if m.endswith("e") and len(m) > 4:
        m = m[:-1]
    return m


def mots_de_l_enonce(enonce: str, entree: str = "") -> frozenset:
    """Les racines des mots de l'énoncé et du nom de la fonction (`max_of_nth`, `isPalindrome` coupés aux `_` et aux majuscules), de 3
    lettres au moins, hors mots grammaticaux. « Write a function to sort a given matrix… » + `sort_matrix` → {sort, matrix, ascend…}."""
    texte = re.sub(r"([a-z])([A-Z])", r"\1 \2", (enonce or "") + " " + (entree or "").replace("_", " "))
    sortie = set()
    for m in re.findall(r"[a-z]+", texte.lower()):
        if len(m) >= 3 and m not in MOTS_GRAMMATICAUX:
            r = raciner(m)
            if r not in MOTS_GRAMMATICAUX:
                sortie.add(r)
    return frozenset(sortie)


def _etage_du_marcheur(n: ast.AST) -> str:
    """L'étage tel que l'environnement du marcheur l'offre (générateur d'une compréhension fixé, `keywords=keyword(value=?)`)."""
    from code_sachable.demonstrations import etage_du_marcheur
    return etage_du_marcheur(n)


def evenements(code: str | list) -> set[str]:
    """Les événements d'un corps (voir le docstring du module). `code` : le texte d'un module ou d'une fonction, ou une liste
    d'instructions ast. Les définitions (`def`, `class`) ne sont pas des événements, leurs corps le sont ; une docstring non plus.

    Exemple : `result = sorted(M, key=sum)` / `return result` → {i:affectation{cible:nom,valeur:appel}, i:renvoi{valeur:nom},
    g:Call(func=Name,args=Name,keywords=keyword(value=Name)), g:Call(func=?,args=?,keywords=keyword(value=?)), g:Name, g:Name*,
    n:sorted, n:sum, k:key}."""
    if isinstance(code, str):
        try:
            corps = ast.parse(code).body
        except (SyntaxError, ValueError, RecursionError, MemoryError):
            return set()
    else:
        corps = code
    locaux: set[str] = set()
    for st in corps:
        for n in ast.walk(st):
            if isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del)):
                locaux.add(n.id)
            elif isinstance(n, ast.arg):
                locaux.add(n.arg)
            elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                locaux.add(n.name)
    sortie: set[str] = set()
    pile = list(corps)
    while pile:
        st = pile.pop()
        if isinstance(st, ast.Expr) and isinstance(st.value, ast.Constant) and isinstance(st.value.value, str):
            continue
        if isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            pile += st.body
            continue
        if isinstance(st, ast.ExceptHandler):
            pile += st.body
            continue
        try:
            sortie.add("i:" + forme_courte(st))
        except (KeyError, AttributeError):
            pass
        if isinstance(st, ast.Import):
            for a in st.names:
                sortie.add("m:" + a.name)
        elif isinstance(st, ast.ImportFrom) and st.module:
            sortie.add("m:from:" + st.module)
            for a in st.names:
                sortie.add("n:" + a.name)
        for champ in ("body", "orelse", "finalbody", "handlers"):
            pile += getattr(st, champ, None) or []
        for _, e in enfants_expression_d_instruction(st):
            try:
                g = gabarit(e)
            except RecursionError:
                continue
            if g:
                sortie.add("g:" + g)
            for n in ast.walk(e):
                if isinstance(n, ast.expr) and not isinstance(n, ast.Name):
                    try:
                        sortie.add("g:" + etage(n))
                        sortie.add("g:" + _etage_du_marcheur(n))
                        g2 = gabarit(n)
                    except (RecursionError, KeyError):
                        continue
                    if g2:
                        sortie.add("g:" + g2)
                if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id not in locaux:
                    sortie.add("n:" + n.id)
                elif isinstance(n, ast.Attribute):
                    sortie.add("a:" + n.attr)
                elif isinstance(n, ast.keyword) and n.arg:
                    sortie.add("k:" + n.arg)
                elif isinstance(n, ast.Constant) and not isinstance(n.value, bytes):
                    r = repr(n.value)
                    if len(r) <= LITTERAL_MAX:
                        sortie.add("l:" + r)
            for n in ast.walk(e):
                if isinstance(n, ast.Call):
                    for k in n.keywords:
                        if k.arg:
                            sortie.add("k:" + k.arg)
    return sortie


# ═══════════════════════════════ les comptes mots × événements ═══════════════════════════════

class Association:
    """Les comptes n(w), n(e), n(w, e) sur N documents ; les documents de MBPP sont gardés un par un (pour les retirer : `exclure`).

    Exemple : `A.ajouter("mbpp/601", {"sort", "list"}, {"n:sorted", "i:renvoi{valeur:appel}"})` ; `A.releve("n:sorted", {"sort"})`
    → un nombre positif si « sort » vient plus souvent avec `sorted` que la moyenne des énoncés."""

    def __init__(self):
        self.N = 0
        self.n_w: Counter = Counter()
        self.n_e: Counter = Counter()
        self.n_we: dict[str, Counter] = defaultdict(Counter)
        self.docs: dict[str, tuple[frozenset, frozenset]] = {}

    def ajouter(self, ident: str | None, mots: frozenset, evts: set, garder: bool = True) -> None:
        if not mots or not evts:
            return
        self.N += 1
        self.n_w.update(mots)
        self.n_e.update(evts)
        for w in mots:
            self.n_we[w].update(evts)
        if garder and ident is not None:
            self.docs[ident] = (frozenset(mots), frozenset(evts))

    def fusionner(self, autre: "Association") -> None:
        self.N += autre.N
        self.n_w.update(autre.n_w)
        self.n_e.update(autre.n_e)
        for w, c in autre.n_we.items():
            self.n_we[w].update(c)

    def elaguer(self, min_mot: int = 3, min_evt: int = 3, min_paire: int = 2) -> None:
        """Retire les mots et les événements rares, et les paires vues moins de `min_paire` fois (le lissage les remplace par 0)."""
        self.n_w = Counter({w: n for w, n in self.n_w.items() if n >= min_mot})
        self.n_e = Counter({e: n for e, n in self.n_e.items() if n >= min_evt})
        garde = defaultdict(Counter)
        for w, c in self.n_we.items():
            if w in self.n_w:
                d = Counter({e: n for e, n in c.items() if n >= min_paire and e in self.n_e})
                if d:
                    garde[w] = d
        self.n_we = garde

    def releve(self, e: str, mots: frozenset, alpha: float, plancher: float, exclure: str | None = None) -> float:
        """Σ_w max(plancher, log[(n(w,e) + α p(e)) / ((n(w) + α) p(e))]) — sans le document `exclure` s'il est compté."""
        ne = self.n_e.get(e, 0)
        doc = self.docs.get(exclure) if exclure is not None else None
        N = self.N
        if doc is not None:
            N -= 1
            if e in doc[1]:
                ne -= 1
        if ne < MIN_DOCS:
            return 0.0
        p = (ne + 1) / (N + 2)
        s = 0.0
        for w in mots:
            nw = self.n_w.get(w, 0)
            if nw <= 0:
                continue
            nwe = self.n_we[w].get(e, 0) if w in self.n_we else 0
            if doc is not None and w in doc[0]:
                nw -= 1
                if e in doc[1]:
                    nwe -= 1
                if nw <= 0:
                    continue
            r = math.log((nwe + alpha * p) / ((nw + alpha) * p))
            s += max(plancher, r)
        return s

    def etat(self) -> dict:
        return {"N": self.N, "n_w": dict(self.n_w), "n_e": dict(self.n_e), "n_we": {w: dict(c) for w, c in self.n_we.items()},
                "docs": {k: (sorted(a), sorted(b)) for k, (a, b) in self.docs.items()}}

    @classmethod
    def depuis(cls, etat: dict) -> "Association":
        a = cls()
        a.N = etat["N"]
        a.n_w = Counter(etat["n_w"])
        a.n_e = Counter(etat["n_e"])
        a.n_we = defaultdict(Counter, {w: Counter(c) for w, c in etat["n_we"].items()})
        a.docs = {k: (frozenset(x), frozenset(y)) for k, (x, y) in etat.get("docs", {}).items()}
        return a


def association_mbpp(cotes: tuple = ("train", "prompt")) -> Association:
    """Un document par tâche de MBPP full des côtés donnés : mots de l'énoncé et du nom de la fonction, événements de la référence."""
    from code_sachable.taches import lire
    A = Association()
    for t in lire("mbpp-full"):
        if t["cote"] in cotes and t.get("analysable"):
            A.ajouter(t["id"], mots_de_l_enonce(t.get("enonce", ""), t["entree"]), evenements(t["code"]))
    return A


# ═══════════════════════════════ les docstrings du corpus ═══════════════════════════════

INSTRUCTIONS_MAX_CORPUS = 30


def premiere_phrase(doc: str) -> str:
    """La première phrase d'une docstring : jusqu'au premier point suivi d'un blanc, ou à la première ligne vide."""
    doc = (doc or "").strip().split("\n\n")[0].replace("\n", " ")
    m = re.search(r"\.\s", doc + " ")
    return doc[: m.start()] if m else doc


def _compter_base_corpus(base: str) -> dict:
    """Les documents d'une base du corpus (côté train, hors fichiers de test) : chaque fonction (méthodes comprises) qui a une
    docstring, au plus 30 instructions ; mots = première phrase + nom ; événements = son corps sans la docstring."""
    import takalaya as tk
    from code_sachable.corpus_io import est_fichier_de_test
    from code_sachable.gabarits import fichiers_de_train
    from connaissance.sources import BASES as DOSSIER_BASES
    a = tk.Archive.open(str(DOSSIER_BASES / f"code-{base}.rkyv"))
    A = Association()
    fonctions = 0
    t0 = time.perf_counter()
    for f in fichiers_de_train(base):
        if est_fichier_de_test(f["chemin"]):
            continue
        try:
            arbre = ast.parse(a.source(f["calque"]) or "")
        except (SyntaxError, ValueError, RecursionError, MemoryError):
            continue
        for n in ast.walk(arbre):
            if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            doc = ast.get_docstring(n)
            if not doc:
                continue
            corps = n.body[1:]
            if not corps or sum(1 for x in corps for y in ast.walk(x) if isinstance(y, ast.stmt)) > INSTRUCTIONS_MAX_CORPUS:
                continue
            fonctions += 1
            try:
                A.ajouter(None, mots_de_l_enonce(premiere_phrase(doc), n.name), evenements(corps), garder=False)
            except RecursionError:
                continue
    A.elaguer(min_mot=2, min_evt=2, min_paire=2)
    return {"base": base, "fonctions": fonctions, "secondes": round(time.perf_counter() - t0), "etat": A.etat()}


def compter_corpus(ouvriers: int = 4, journal=print) -> Path:
    """Les comptes des 6 bases du côté train (bibliothèque standard, paquets tiers, CommitPackFT train), fusionnés et élagués."""
    from concurrent.futures import ProcessPoolExecutor
    from code_sachable.corpus_io import BASES
    SORTIE.mkdir(parents=True, exist_ok=True)
    total = Association()
    bilan = {}
    with ProcessPoolExecutor(ouvriers) as ex:
        for r in ex.map(_compter_base_corpus, BASES):
            journal(f"  {r['base']} : {r['fonctions']} fonctions avec docstring, {r['secondes']} s")
            bilan[r["base"]] = r["fonctions"]
            total.fusionner(Association.depuis(r["etat"]))
    total.elaguer(min_mot=3, min_evt=3, min_paire=2)
    chemin = SORTIE / "enonce-corpus.pkl"
    with chemin.open("wb") as f:
        pickle.dump(total.etat(), f, protocol=5)
    bilan.update(documents=total.N, mots=len(total.n_w), evenements=len(total.n_e),
                 paires=sum(len(c) for c in total.n_we.values()))
    (SORTIE / "enonce-corpus.bilan.json").write_text(json.dumps(bilan, ensure_ascii=False, indent=1), encoding="utf-8")
    journal(json.dumps(bilan, ensure_ascii=False))
    return chemin


def charger_corpus() -> Association | None:
    chemin = SORTIE / "enonce-corpus.pkl"
    if not chemin.exists():
        return None
    with chemin.open("rb") as f:
        return Association.depuis(pickle.load(f))


# ═══════════════════════════════ le tuteur de l'énoncé ═══════════════════════════════

class TuteursEnonce(Tuteurs):
    """Les tuteurs de C2 (variante choisie par `avec_mots` et `domaine`), chaque liste relevée par les mots de l'énoncé.

    Exemple (MBPP 12, β_d = 1) : à `Call.func`, `sorted` passe devant `len` et `range` parce que « sort » est dans l'énoncé ; au début
    du corps, `renvoi{valeur:appel}` monte si les énoncés qui parlent de tri ont souvent un corps d'une seule instruction `return`."""

    def __init__(self, *args, assoc_domaine: Association | None = None, assoc_corpus: Association | None = None,
                 beta_d: float = 1.0, beta_c: float = 0.0, alpha: float = 5.0, plancher: float = -1.0, borne: float = 8.0, **kw):
        super().__init__(*args, **kw)
        self.assoc_domaine = assoc_domaine
        self.assoc_corpus = assoc_corpus
        self.beta_d, self.beta_c, self.alpha, self.plancher, self.borne = beta_d, beta_c, alpha, plancher, borne
        self.mots_enonce: frozenset = frozenset()
        self.exclure: str | None = None
        self._releves: dict = {}
        self._listes_relevees: dict = {}       # les listes relevées qui ne dépendent que de leurs arguments (instruction, gabarit)

    def regler_enonce(self, **kw) -> None:
        for k, v in kw.items():
            setattr(self, k, v)
        self._releves = {}
        self._listes_relevees = {}

    def pour_tache(self, tache: dict) -> "TuteursEnonce":
        super().pour_tache(tache)
        mots = mots_de_l_enonce(tache.get("enonce", ""), tache.get("entree") or "")
        cle = tache.get("id")
        if mots != self.mots_enonce or cle != self.exclure:
            self.mots_enonce = mots
            self.exclure = cle             # une tâche de MBPP train n'est pas comptée pour elle-même
            self._releves = {}
            self._listes_relevees = {}
        return self

    def releve(self, e: str) -> float:
        if e not in self._releves:
            s = 0.0
            if self.beta_d and self.assoc_domaine is not None:
                s += self.beta_d * self.assoc_domaine.releve(e, self.mots_enonce, self.alpha, self.plancher, self.exclure)
            if self.beta_c and self.assoc_corpus is not None:
                s += self.beta_c * self.assoc_corpus.releve(e, self.mots_enonce, self.alpha, self.plancher)
            self._releves[e] = max(-self.borne, min(self.borne, s))
        return self._releves[e]

    def _relever(self, options: list[Option], prefixe: str, facteur: float = 1.0) -> list[Option]:
        if not self.mots_enonce or not (self.beta_d or self.beta_c) or facteur == 0.0:
            return options
        releves = [0.0 if str(o.valeur) == FIN else facteur * self.releve(prefixe + str(o.valeur)) for o in options]
        sortie = []
        for o, b in zip(options, releves):
            sortie.append(o if b == 0.0 else Option(o.valeur, max(o.score, 1e-12) * math.exp(b), o.source + "+énoncé"))
        sortie.sort(key=lambda o: -o.score)
        return sortie

    def instructions(self, f2: str, f1: str, place: str) -> list[Option]:
        cle = ("i", f2, f1, place, self.domaine is not None)
        if cle not in self._listes_relevees:
            self._listes_relevees[cle] = self._relever(super().instructions(f2, f1, place), "i:")
        return self._listes_relevees[cle]

    def formes(self, site: str, racines: frozenset | None = None) -> list[Option]:
        cle = ("g", site, racines, self.domaine is not None)
        if cle not in self._listes_relevees:
            self._listes_relevees[cle] = self._relever(super().formes(site, racines), "g:")
        return self._listes_relevees[cle]

    def noms(self, site, portee) -> list[Option]:
        """Avec `noms_par_place` : le relèvement d'un nom est multiplié par la part des noms non locaux (natifs et globaux) lus à
        cette place dans le corpus — 0,93 à `Call.func` (« ⟨?⟩(…) »), 0,10 à `Call.args`, 0,05 à `Return.value`. Sans cela, « sort »
        relève `sorted` à toutes les places, et à l'argument de `sorted(⟨?⟩, key=…)` (MBPP 12) `sorted` passe devant le paramètre `M`."""
        facteur = 1.0
        if getattr(self, "noms_par_place", False):
            c = self.G.classe_des_noms.get(site, {})
            total = sum(c.values())
            facteur = (c.get("natif", 0) + c.get("global", 0)) / total if total else 1.0
        return self._relever(super().noms(site, portee), "n:", facteur)

    def attributs(self, recepteur, portee, types_recepteur) -> list[Option]:
        return self._relever(super().attributs(recepteur, portee, types_recepteur), "a:")

    def litteraux(self, sorte: str, specification: list) -> list[Option]:
        return self._relever(super().litteraux(sorte, specification), "l:")

    def mots_cles(self, appele: str) -> list[Option]:
        return self._relever(super().mots_cles(appele), "k:")

    def modules(self) -> list[Option]:
        cle = ("m", self.domaine is not None)
        if cle not in self._listes_relevees:
            self._listes_relevees[cle] = self._relever(super().modules(), "m:")
        return self._listes_relevees[cle]

    def noms_importables(self, module: str) -> list[Option]:
        return self._relever(super().noms_importables(module), "n:")


REGLAGE = SORTIE / "enonce-reglage.json"


def tuteurs_enonce(base: Tuteurs | None = None, reglage: dict | None = None, corpus: bool = True) -> TuteursEnonce:
    """Le tuteur de l'énoncé sur la variante principale de C2 (`corpus+demande+mbpp-train`), réglé par `enonce-reglage.json` s'il
    existe. `base` : des tuteurs déjà chargés dont on reprend les comptes (évite de relire `gabarits.pkl`)."""
    from code_sachable.taches import lire
    if reglage is None:
        reglage = json.loads(REGLAGE.read_text(encoding="utf-8"))["meilleur"] if REGLAGE.exists() else {}
    kw = {} if base is None else {"comptes": base.G, "successions": base.S, "types": base.T}
    T = TuteursEnonce(assoc_domaine=association_mbpp(), assoc_corpus=charger_corpus() if corpus else None, **kw,
                      **{k: v for k, v in reglage.items() if k in ("beta_d", "beta_c", "alpha", "plancher", "borne")})
    T.noms_par_place = bool(reglage.get("noms_par_place", False))
    T.avec_mots = True
    T.domaine = ComptesDomaine([t["code"] for t in lire("mbpp-full") if t["cote"] == "train"])
    return T


# ═══════════════════════════════ la mesure : rangs et couverture ═══════════════════════════════

def mesurer_couverture(T: Tuteurs, taches: list[dict]) -> dict:
    """La couverture de C2 (`couverture.Mesureur`) avec ces tuteurs : exprimable à N = 20 / 100 / ∞, et le rang du gabarit entier et de
    l'instruction de la référence (top-1 / 5 / 20), plus la somme des log du rang des choix de structure (instruction et gabarit
    entier présent dans la liste : plus petit = la recherche les atteint plus tôt)."""
    from code_sachable.couverture import Mesureur, agreger
    M = Mesureur(T)
    resultats = []
    for t in taches:
        try:
            resultats.append(M.mesurer(t))
        except (SyntaxError, RecursionError):
            pass
    a = agreger(resultats)
    rangs = a["rangs par sorte"]
    log_structure = 0.0
    for r in resultats:
        for s, rg, _ in r["evenements"]:
            if s in ("instruction", "gabarit") and rg:
                log_structure += math.log(rg)
    par = a["couverture par k"]["tous"]
    return {"tâches": len(resultats), "exprimable N = 20": round(par["exprimable à N = 20"], 4),
            "exprimable N = 100": round(par["exprimable à N = 100"], 4), "exprimable N = ∞": round(par["exprimable à N = ∞"], 4),
            "rangs": {s: {k: round(v, 4) if isinstance(v, float) else v for k, v in rangs[s].items()}
                      for s in ("instruction", "gabarit", "nom lu", "attribut", "littéral", "mot-clé", "module importé") if s in rangs},
            "somme log rang structure": round(log_structure, 1),
            "premier choix manquant à N = 20": a.get("premier choix manquant à N = 20"),
            "_resultats": resultats}


def regler(journal=print) -> dict:
    """La grille sur MBPP validation (90 tâches) : β_d, β_c, α, plancher ; critère = exprimable à N = 20 + exprimable à N = 100, puis
    la plus petite somme des log du rang des choix de structure."""
    from code_sachable.taches import appliquer_protocole, lire
    T = tuteurs_enonce(reglage={})
    taches = [appliquer_protocole(t, "A") for t in lire("mbpp-full")
              if t["cote"] == "validation" and t.get("analysable") and t.get("reference_verte", True)]
    lignes = []
    grille = [(bd, bc, al, pl) for bd in (0.0, 0.25, 0.5, 1.0) for bc in (0.0, 0.25, 0.5, 1.0) for al in (2.0, 5.0, 20.0)
              for pl in (-1.0, 0.0) if not (bd == 0 and bc == 0 and (al, pl) != (5.0, -1.0))]
    t0 = time.perf_counter()
    for bd, bc, al, pl in grille:
        T.regler_enonce(beta_d=bd, beta_c=bc, alpha=al, plancher=pl)
        m = mesurer_couverture(T, taches)
        ligne = {"beta_d": bd, "beta_c": bc, "alpha": al, "plancher": pl, "N20": m["exprimable N = 20"], "N100": m["exprimable N = 100"],
                 "log_structure": m["somme log rang structure"],
                 "gabarit top-20": m["rangs"]["gabarit"]["top-20"], "instruction top-5": m["rangs"]["instruction"]["top-5"]}
        lignes.append(ligne)
        journal(json.dumps(ligne, ensure_ascii=False) + f"  ({time.perf_counter() - t0:.0f} s)")
    meilleur = max(lignes, key=lambda x: (round(x["N20"] + x["N100"], 4), -x["log_structure"]))
    sortie = {"meilleur": {k: meilleur[k] for k in ("beta_d", "beta_c", "alpha", "plancher")}, "grille": lignes,
              "critère": "exprimable à N = 20 + à N = 100 sur MBPP validation, puis somme des log du rang (instruction, gabarit)"}
    SORTIE.mkdir(parents=True, exist_ok=True)
    REGLAGE.write_text(json.dumps(sortie, ensure_ascii=False, indent=1), encoding="utf-8")
    return sortie


def couverture_test(jeux=("mbpp-full",), journal=print) -> dict:
    """Avant / après sur les tâches de test (MBPP test ; HumanEval) : la variante principale de C2 contre le tuteur de l'énoncé
    (domaine seul, domaine + corpus) au réglage retenu."""
    from code_sachable.taches import appliquer_protocole, lire
    reglage = json.loads(REGLAGE.read_text(encoding="utf-8"))["meilleur"]
    T = tuteurs_enonce(reglage=reglage)
    bilan = {"réglage": reglage}
    for jeu in jeux:
        taches = [appliquer_protocole(t, "A") for t in lire(jeu)
                  if t["cote"] == "test" and t.get("analysable") and t.get("reference_verte", True)]
        bilan[jeu] = {}
        for nom, r in (("C2 (corpus+demande+mbpp-train)", {"beta_d": 0.0, "beta_c": 0.0}),
                       ("énoncé, MBPP train seul", {**reglage, "beta_c": 0.0}),
                       ("énoncé, MBPP train + docstrings du corpus", reglage)):
            T.regler_enonce(**r)
            m = mesurer_couverture(T, taches)
            res = m.pop("_resultats")
            bilan[jeu][nom] = m
            with (SORTIE / f"couverture-enonce-{jeu}-{nom.split(' ')[0].split(',')[0]}{'-corpus' if 'corpus' in nom and 'énoncé' in nom else ''}.jsonl").open(
                    "w", encoding="utf-8") as f:
                for x in res:
                    f.write(json.dumps(x, ensure_ascii=False) + "\n")
            journal(f"{jeu} / {nom} : N = 20 / 100 / ∞ : {m['exprimable N = 20']:.1%} / {m['exprimable N = 100']:.1%} / "
                    f"{m['exprimable N = ∞']:.1%} ; gabarit top-1 / 5 / 20 : {m['rangs']['gabarit']['top-1']:.1%} / "
                    f"{m['rangs']['gabarit']['top-5']:.1%} / {m['rangs']['gabarit']['top-20']:.1%} ; instruction : "
                    f"{m['rangs']['instruction']['top-1']:.1%} / {m['rangs']['instruction']['top-5']:.1%} / "
                    f"{m['rangs']['instruction']['top-20']:.1%}")
    (SORTIE / "couverture-enonce.bilan.json").write_text(json.dumps(bilan, ensure_ascii=False, indent=1), encoding="utf-8")
    return bilan


def main() -> None:
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("commande", choices=("compter-corpus", "regler", "couverture"))
    p.add_argument("--ouvriers", type=int, default=4)
    p.add_argument("--jeux", nargs="+", default=["mbpp-full"])
    a = p.parse_args()
    if a.commande == "compter-corpus":
        compter_corpus(a.ouvriers)
    elif a.commande == "regler":
        print(json.dumps(regler()["meilleur"], ensure_ascii=False))
    else:
        couverture_test(tuple(a.jeux))


# ═══════════════════════════════ le solveur et l'environnement avec des listes propres à la tâche ═══════════════════════════════

class _ListesParTache:
    """Le solveur de C3 et l'environnement du marcheur gardent les listes d'instructions et de gabarits d'une tâche à l'autre
    (`_listes`, elles ne dépendaient que de la place) ; relevées par l'énoncé, elles dépendent de la tâche : on les vide à chaque tâche."""

    def depart(self, tache: dict):
        if tache.get("id") != getattr(self, "_tache_des_listes", None):
            self._listes.clear()
            self._tache_des_listes = tache.get("id")
        return super().depart(tache)


def solveur_enonce(T: Tuteurs, *args, **kw):
    """Le solveur de C3 (`solveur.Solveur`) dont les listes sont refaites à chaque tâche."""
    from code_sachable.solveur import Solveur

    class SolveurEnonce(_ListesParTache, Solveur):
        def _options(self, e):
            # le défaut de C3 relevé en C4 : le trou `nom_importe` lit le module comme une chaîne alors que c'est un couple
            # ("feuille", module) ; le solveur de C3 n'y arrivait jamais (`from … import …` hors de ses 10 instructions), celui de
            # l'énoncé y arrive (les mots de l'énoncé font entrer `import_depuis` dans les 10 premières instructions)
            t = e.pile[0]
            if t.sorte == "nom_importe":
                m = e.remplis.get(t.ref)
                return self._coupe("nom_importe", self.T.noms_importables(m[1] if isinstance(m, tuple) else str(m or "")))
            return super()._options(e)

    return SolveurEnonce(T, *args, **kw)


def environnement_enonce(T: Tuteurs, **kw):
    """L'environnement du marcheur (`demonstrations.Environnement`) dont les listes sont refaites à chaque tâche."""
    from code_sachable.demonstrations import Environnement

    class EnvironnementEnonce(_ListesParTache, Environnement):
        pass

    return EnvironnementEnonce(T, **kw)


if __name__ == "__main__":
    main()
