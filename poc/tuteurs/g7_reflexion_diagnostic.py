"""Les tuteurs du groupe G7 — la réflexion, le diagnostic (docs/PLAN-TUTEUR.md §4, cas 2, 3, 4, 5, 14, 15, 16, 17, 18, 19, 20).

De quoi on parle. Une tâche de **réparation** (jeu `data/jeux/reflexion-v3/`, rapport P4 §4) : une fonction de `poc/` (instantané
`ae2d2a5`) a reçu une **mutation** — un `==` changé en `!=`, un argument retiré d'un appel, un entier ± 1, un `and` changé en `or`, un
`return x` changé en `return y`, une condition niée — et un test est devenu rouge. Le but nomme la fonction ; il faut trouver l'endroit et
remettre le texte d'origine. Une tâche **faute** : même chose, mais le but nomme le test, pas la fonction (la faute est à 1 à 3 crans
d'appel du test).

Une **hypothèse de correction** (`Correction`) est un changement précis du texte fautif : (sorte, octet du site, valeur). Exemple réel
(dev, `réparation:poc/ingestion/regles/voisinage.py:autre_parente.parente:217:comparaison:15613`) : le texte fautif a `!=` à la ligne 217,
octet 15613 ; la correction attendue est `Correction("comparaison", 15613, "==")`. Toutes les hypothèses d'une fonction s'énumèrent à
partir de son texte (`hypotheses_de`) : chaque comparaison inversée, chaque `and`/`or` échangé, chaque entier ± 1, chaque `return x` vers une
autre variable locale, chaque condition niée ou dé-niée, chaque appel où un nom est inséré à un rang. Les tuteurs de ce module rangent ces
listes fermées (ou des listes de lignes, de tests, de versions) avec un score tiré des comptes du train, de la trace, de l'exécution.

Chaque tuteur : `tuteur_<nom>(contexte) -> list[Option]` ; le contexte est un dictionnaire construit par `contexte_de_reparation` (et,
pour l'exécution, complété par `g7_reflexion_execution`). Les comptes appris (`Comptes`) viennent du côté train seulement ; les mesures se
font sur dev + test (partage par fichier de P4 : 0 fichier en commun).
"""

from __future__ import annotations

import ast
import gzip
import json
import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from tuteurs import RACINE_POC, Option

INSTANTANE = RACINE_POC / "data" / "reflexion" / "instantanes" / "ae2d2a56aee0"
JEU_V3 = RACINE_POC / "data" / "jeux" / "reflexion-v3"
DOSSIER_G7 = RACINE_POC / "data" / "tuteurs" / "g7_reflexion_diagnostic"
SORTES = ("comparaison", "booléen", "argument_supprimé", "constante", "renvoi", "condition_niée")
INVERSE_COMPARAISON = {"<": "<=", "<=": "<", ">": ">=", ">=": ">", "==": "!=", "!=": "=="}
TEXTE_COMPARAISON = {ast.Lt: "<", ast.LtE: "<=", ast.Gt: ">", ast.GtE: ">=", ast.Eq: "==", ast.NotEq: "!="}
PRIMAIRES = (ast.Name, ast.Attribute, ast.Call, ast.Subscript, ast.Compare)


# ═══════════════════════════════ les données ═══════════════════════════════

def charger_taches(familles: tuple[str, ...] = ("réparation",), cotes: tuple[str, ...] = ("train", "dev", "test")) -> list[dict]:
    """Les tâches du jeu v3, sans les fenêtres.

    À quoi ça sert : tout ce module part de ces tâches (la mutation, la trace, les actions du solveur).
    Exemple : charger_taches(("réparation",), ("dev",)) → 316 tâches ; t["mutation"] = {"sorte": "comparaison", "ligne": 217, …}.
    Ce qu'elle fait : lit `train|dev|test.jsonl.gz`, garde les familles voulues, remplace les pas par la liste des actions et des retours.
    """
    sortie = []
    for cote in cotes:
        with gzip.open(JEU_V3 / f"{cote}.jsonl.gz", "rt", encoding="utf-8") as f:
            for ligne in f:
                d = json.loads(ligne)
                if d["famille"] not in familles:
                    continue
                pas = d.pop("pas")
                d["actions"] = [p["action"] for p in pas]
                d["retours"] = [p.get("retour", "") for p in pas]
                d["fenetre_2"] = pas[1].get("fenêtre", "") if len(pas) > 1 else ""
                sortie.append(d)
    return sortie


@lru_cache(maxsize=512)
def texte_d_origine(chemin: str) -> str:
    """Le texte d'un fichier de l'instantané `ae2d2a5` (« poc/… »)."""
    return (INSTANTANE / chemin).read_text(encoding="utf-8")


def _octets_debuts(texte: str) -> tuple[bytes, list[int]]:
    octets = texte.encode("utf-8")
    return octets, [0] + [k + 1 for k, c in enumerate(octets) if c == 10]


def texte_fautif(tache: dict) -> str:
    """Le texte muté du fichier de la tâche, refait depuis l'instantané et la mutation (preuve `ast` comprise).

    À quoi ça sert : le jeu ne garde pas le texte muté ; les tuteurs lisent le code tel que l'agent le voit.
    Exemple : pour la mutation {"sorte": "comparaison", "début": 15613, "ancien": "==", "nouveau": "!="} → le fichier où ce `==` est `!=`.
    Ce qu'elle fait : réparation — relance `taches.mutations_de` sur la fonction (tirages par sha256, donc les mêmes choix) et garde celle
    qui a la même sorte, le même octet, les mêmes valeurs ; faute — `recherche.muter` sur le nœud qui commence à l'octet du site.
    """
    from reflexion.taches import mutations_de
    texte = texte_d_origine(tache["fichier"])
    if tache["famille"] == "faute":
        from reflexion.recherche import muter
        s = tache["site"]
        octets, debuts = _octets_debuts(texte)
        classes = {"comparaison": ast.Compare, "opération_booléenne": ast.BoolOp, "opération_binaire": ast.BinOp, "littéral": ast.Constant}
        for n in ast.walk(ast.parse(texte)):
            if isinstance(n, classes.get(s["type"], ())) and debuts[n.lineno - 1] + n.col_offset == s["début"]:
                r = muter(texte, s["type"], s["début"], debuts[n.end_lineno - 1] + n.end_col_offset)
                if r is not None and r[1] == s["ancien"] and r[2] == s["nouveau"]:
                    return r[0]
        raise ValueError(f"faute introuvable : {tache['id']}")
    m = tache["mutation"]
    definition = definition_de_la_fonction(texte, tache["fonction"], m["ligne"])
    cle = f"réparation:{tache['fichier']}:{tache['fonction']}"
    for x in mutations_de(texte, definition, cle):
        if x["sorte"] != m["sorte"] or x["début"] != m["début"] or x["ligne"] != m["ligne"]:
            continue
        if any(x.get(k) != m.get(k) for k in ("ancien", "nouveau", "rang", "nom") if k in m):
            continue
        mute = x["preuve"]()
        if mute is not None:
            return mute
    raise ValueError(f"mutation introuvable : {tache['id']}")


def definition_de_la_fonction(texte: str | ast.AST, qualifie: str, ligne: int | None = None) -> ast.FunctionDef:
    """La définition `ast` d'une fonction par son nom qualifié (« Classe.methode », « englobante.emboitee »).

    Exemple : definition_de_la_fonction(texte, "autre_parente.parente") → le `def parente` emboîté dans `autre_parente`.
    Ce qu'elle fait : parcourt l'arbre avec la pile des noms de classe et de fonction ; si plusieurs conviennent, garde celle qui contient
    `ligne`.
    """
    arbre = ast.parse(texte) if isinstance(texte, str) else texte
    trouvees = []

    def descendre(noeud, pile):
        for enfant in ast.iter_child_nodes(noeud):
            if isinstance(enfant, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                chemin = pile + [enfant.name]
                if not isinstance(enfant, ast.ClassDef) and ".".join(chemin) == qualifie:
                    trouvees.append(enfant)
                descendre(enfant, chemin)
            else:
                descendre(enfant, pile)
    descendre(arbre, [])
    if not trouvees:
        nom = qualifie.split(".")[-1]
        trouvees = [n for n in ast.walk(arbre) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == nom]
    if ligne is not None:
        dedans = [d for d in trouvees if d.lineno <= ligne <= d.end_lineno]
        trouvees = dedans or trouvees
    if not trouvees:
        raise ValueError(f"def {qualifie} introuvable")
    return min(trouvees, key=lambda d: d.end_lineno - d.lineno)


def noeuds_de_la_fonction(definition: ast.AST):
    """Les nœuds du corps d'une définition sans descendre dans une fonction, une lambda ou une classe emboîtées (comme P4)."""
    pile = list(ast.iter_child_nodes(definition))
    while pile:
        n = pile.pop(0)
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
            continue
        yield n
        pile.extend(ast.iter_child_nodes(n))


def locales_de(definition: ast.AST) -> list[str]:
    """Les paramètres puis les noms écrits par la fonction, dans l'ordre, sans doublon (comme `taches._locales`)."""
    a = definition.args
    noms = [x.arg for x in a.posonlyargs + a.args + a.kwonlyargs]
    for n in noeuds_de_la_fonction(definition):
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
            noms.append(n.id)
    return list(dict.fromkeys(noms))


def noms_morts(definition: ast.AST) -> set[str]:
    """Les noms écrits (ou reçus en paramètre) que la fonction ne lit jamais, sous-fonctions comprises.

    À quoi ça sert : retirer l'argument `c` d'un appel ou renvoyer `y` au lieu de `x` laisse souvent `c` ou `x` écrit et jamais lu — le
    nom mort désigne la valeur à remettre. Exemple : `for c in xs: total += f()` (l'appel avait `c`) → {"c"}.
    """
    lus = {n.id for n in ast.walk(definition) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}
    return {x for x in locales_de(definition) if x not in lus and x not in ("self", "cls", "_")}


# ═══════════════════════════════ les hypothèses de correction ═══════════════════════════════

@dataclass(frozen=True)
class Correction:
    """Une hypothèse de correction : remettre `valeur` au site de sorte `sorte` qui commence à l'octet `debut` du texte fautif.

    Exemple : Correction("comparaison", 15613, "=="), Correction("argument_supprimé", 10860, "1:c") (insérer le nom `c` au rang 1),
    Correction("condition_niée", 11030, "retirer") ; `ligne` (pour l'affichage et les tuteurs de lieu) n'entre pas dans l'égalité.
    """

    sorte: str
    debut: int
    valeur: str
    ligne: int = field(default=0, compare=False)
    appel: str = field(default="", compare=False)       # le nom appelé (argument) ; le nom actuel (renvoi) ; l'opérateur actuel


def correction_attendue(tache: dict) -> Correction:
    """La correction qui remet le texte d'origine (la vérité de la tâche de réparation)."""
    m = tache["mutation"]
    s = m["sorte"]
    if s == "argument_supprimé":
        return Correction(s, m["début"], f"{m['rang']}:{m['nom']}", m["ligne"])
    if s == "condition_niée":
        return Correction(s, m["début"], "retirer" if m["nouveau"] == "not" else "ajouter", m["ligne"], m["nouveau"])
    return Correction(s, m["début"], str(m["ancien"]), m["ligne"], str(m["nouveau"]))


def nom_appele(appel: ast.Call) -> str:
    f = appel.func
    return f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else ""


def hypotheses_de(texte: str, definition: ast.AST, noms_candidats: list[str] | None = None) -> list[Correction]:
    """Toutes les corrections d'une des six sortes possibles dans une fonction du texte fautif (la liste fermée de départ).

    À quoi ça sert : la grammaire de la réparation — ce que la tâche permet sans rien savoir de l'erreur (le témoin naïf de 3, 4, 5, 15).
    Exemple : `if a == b and c: return x` avec les locales a, b, c, x, y → comparaison `!=` ; booléen `or` ; condition niée « ajouter » ;
    renvoi `a`, `b`, `c`, `y` ; …
    Ce qu'elle fait : parcourt les nœuds de la fonction comme `taches.mutations_de`, aux mêmes octets ; pour l'argument, chaque nom
    candidat (locales et noms lus dans la fonction) à chaque rang de 1 à n + 1 des arguments positionnels.
    """
    octets, debuts = _octets_debuts(texte)
    locales = locales_de(definition)
    if noms_candidats is None:
        lus = [n.id for n in noeuds_de_la_fonction(definition) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)]
        noms_candidats = list(dict.fromkeys(locales + lus))
    sortie: list[Correction] = []

    def debut(n):
        return debuts[n.lineno - 1] + n.col_offset
    for n in noeuds_de_la_fonction(definition):
        if isinstance(n, ast.Compare) and len(n.ops) == 1 and type(n.ops[0]) in TEXTE_COMPARAISON:
            actuel = TEXTE_COMPARAISON[type(n.ops[0])]
            sortie.append(Correction("comparaison", debut(n), INVERSE_COMPARAISON[actuel], n.lineno, actuel))
        elif isinstance(n, ast.BoolOp) and len(n.values) == 2:
            actuel = "and" if isinstance(n.op, ast.And) else "or"
            sortie.append(Correction("booléen", debut(n), "or" if actuel == "and" else "and", n.lineno, actuel))
        elif isinstance(n, ast.Call) and not any(isinstance(x, ast.Starred) for x in n.args) and not any(k.arg is None for k in n.keywords):
            for rang in range(1, len(n.args) + 2):
                for nom in noms_candidats:
                    sortie.append(Correction("argument_supprimé", debut(n), f"{rang}:{nom}", n.lineno, nom_appele(n)))
        elif isinstance(n, ast.Constant) and type(n.value) is int:
            for v in (n.value - 1, n.value + 1):
                if v >= 0:
                    sortie.append(Correction("constante", debut(n), str(v), n.lineno, str(n.value)))
        elif isinstance(n, ast.Return) and isinstance(n.value, ast.Name):
            for y in locales:
                if y != n.value.id:
                    sortie.append(Correction("renvoi", debut(n.value), y, n.lineno, n.value.id))
        if isinstance(n, (ast.If, ast.While)):
            c = n.test
            if isinstance(c, ast.UnaryOp) and isinstance(c.op, ast.Not) and isinstance(c.operand, PRIMAIRES):
                sortie.append(Correction("condition_niée", debut(c), "retirer", n.lineno, "not"))
            elif isinstance(c, PRIMAIRES):
                sortie.append(Correction("condition_niée", debut(c), "ajouter", n.lineno, ""))
    return sortie


def appliquer(texte: str, definition: ast.AST, c: Correction) -> str | None:
    """Le texte où la correction `c` est faite (pour l'exécuter) ; rien si le site ne se retrouve pas.

    Exemple : appliquer(texte, d, Correction("comparaison", 15613, "==")) → le texte où le `!=` de l'octet 15613 redevient `==`.
    """
    octets, debuts = _octets_debuts(texte)

    def debut(n):
        return debuts[n.lineno - 1] + n.col_offset

    def fin(n):
        return debuts[n.end_lineno - 1] + n.end_col_offset

    def remplacer(a, b, neuf):
        return (octets[:a] + neuf.encode("utf-8") + octets[b:]).decode("utf-8")
    for n in noeuds_de_la_fonction(definition):
        if c.sorte == "comparaison" and isinstance(n, ast.Compare) and debut(n) == c.debut and len(n.ops) == 1:
            a, b = fin(n.left), debut(n.comparators[0])
            trou = octets[a:b].decode("utf-8")
            actuel = TEXTE_COMPARAISON.get(type(n.ops[0]))
            if actuel is None:
                return None
            motif = {"<": r"<(?!=)", ">": r">(?!=)"}.get(actuel, re.escape(actuel))
            return remplacer(a, b, re.sub(motif, c.valeur, trou, count=1))
        if c.sorte == "booléen" and isinstance(n, ast.BoolOp) and debut(n) == c.debut and len(n.values) == 2:
            a, b = fin(n.values[0]), debut(n.values[1])
            trou = octets[a:b].decode("utf-8")
            return remplacer(a, b, re.sub(r"\b(and|or)\b", c.valeur, trou, count=1))
        if c.sorte == "constante" and isinstance(n, ast.Constant) and type(n.value) is int and debut(n) == c.debut:
            return remplacer(debut(n), fin(n), c.valeur)
        if c.sorte == "renvoi" and isinstance(n, ast.Return) and isinstance(n.value, ast.Name) and debut(n.value) == c.debut:
            return remplacer(debut(n.value), fin(n.value), c.valeur)
        if c.sorte == "condition_niée" and isinstance(n, (ast.If, ast.While)) and debut(n.test) == c.debut:
            t = n.test
            if c.valeur == "retirer" and isinstance(t, ast.UnaryOp):
                return remplacer(debut(t), debut(t.operand), "")
            if c.valeur == "ajouter":
                return remplacer(debut(t), debut(t), "not ")
            return None
        if c.sorte == "argument_supprimé" and isinstance(n, ast.Call) and debut(n) == c.debut:
            rang, nom = c.valeur.split(":", 1)
            rang = int(rang)
            if rang <= len(n.args):
                a = debut(n.args[rang - 1])
                return remplacer(a, a, nom + ", ")
            articles = sorted(n.args + n.keywords, key=lambda x: (x.lineno, x.col_offset))
            if n.args:
                a = fin(n.args[-1])
                return remplacer(a, a, ", " + nom)
            if articles:
                a = debut(articles[0])
                return remplacer(a, a, nom + ", ")
            a = fin(n) - 1                       # `f()` : avant la parenthèse fermante
            return remplacer(a, a, nom)
    return None


# ═══════════════════════════════ la signature d'erreur ═══════════════════════════════

def type_de_valeur(texte: str | None) -> str:
    """La sorte d'une valeur rendue par la trace (« None », « 3 », « 'brother' », « [..] ») : None, bool, int, float, str, list, dict,
    tuple, objet ; « absent » si rien."""
    if texte is None:
        return "absent"
    t = texte.strip()
    if t == "None":
        return "None"
    if t in ("True", "False"):
        return "bool"
    if re.fullmatch(r"-?\d+", t):
        return "int"
    if re.fullmatch(r"-?\d+\.\d*(e-?\d+)?", t):
        return "float"
    if t[:1] in "'\"":
        return "str"
    return {"[": "list", "{": "dict", "(": "tuple"}.get(t[:1], "objet")


def gabarit_du_message(message: str) -> str:
    """Le message d'erreur sans ses valeurs : chaînes → S, nombres → N, appels nommés → F().

    Exemple : « Index.fichier_de() missing 1 required positional argument: 'noeud' » → « F() missing N required positional argument: S ».
    """
    s = re.sub(r"'[^']*'|\"[^\"]*\"", "S", message or "")
    s = re.sub(r"[A-Za-z_][\w.]*\(\)", "F()", s)       # (défaut connu : « f.<locals>.g() » garde « f.<locals>. », voir le rapport)
    s = re.sub(r"\b\d+(\.\d+)?\b", "N", s)
    return s[:60]


def signature_d_erreur(tache: dict) -> dict:
    """La signature d'erreur d'une tâche, lue dans la trace du premier test rouge (faits `erreur_de_test` de P4).

    À quoi ça sert : la clé des comptes du cas 3 (signature → sorte de mutation) et la similarité du cas 5.
    Exemple : {"exception": "AssertionError", "gabarit": "assert None == S", "comparaison": "==:None:str", "atteint": False,
    "cadres": 1, "rouges": 1}.
    Ce qu'elle fait : exception, gabarit du message, forme de la comparaison (opérateur, sortes des deux côtés), si un cadre de la trace
    est dans la fonction nommée, nombre de cadres, nombre de tests rouges (lu dans le retour du premier `lancer_tests`).
    """
    trace = tache.get("trace") or []
    t = trace[0] if trace else {}
    nom = tache["fonction"].split(".")[-1]
    comparaison = t.get("comparaison")
    forme = (f"{comparaison['op']}:{type_de_valeur(comparaison.get('gauche'))}:{type_de_valeur(comparaison.get('droite'))}"
             if comparaison else "sans")
    rouges = 0
    for r in tache.get("retours", [])[:1]:
        x = re.search(r"pytest : échec — (\d+) tests cassés", r)
        rouges = int(x.group(1)) if x else 0
    return {"exception": t.get("exception", "aucune"), "gabarit": gabarit_du_message(t.get("message", "")), "comparaison": forme,
            "atteint": any(c["fonction"].split(".")[-1] == nom and c["fichier"] == tache["fichier"] for c in t.get("cadres", [])),
            "cadres": len(t.get("cadres", [])), "rouges": rouges}


# ═══════════════════════════════ les comptes appris sur le train ═══════════════════════════════

NIVEAUX = (("exception",), ("exception", "atteint"), ("exception", "atteint", "comparaison"), ("exception", "gabarit"))


class Comptes:
    """Les comptes du train que les tuteurs lisent.

    À quoi ça sert : P(sorte | signature) (cas 3), le sens de la constante, le rang de l'argument, la force de la trace, les cas résolus
    (cas 5, 18).
    Exemple : comptes.p_sortes({"exception": "TypeError", …}) → {"argument_supprimé": 0.93, "renvoi": 0.04, …}.
    Ce qu'elle fait : compte sur les tâches de réparation du train seulement ; un repli par niveaux (exception seule, puis + cadre dans la
    fonction, puis + forme de la comparaison, puis + gabarit du message), lissage α (Witten-Bell simplifié : p = (c + α p_parent)/(n + α)).
    """

    def __init__(self, taches_train: list[dict], alpha: float = 2.0):
        self.alpha = alpha
        self.par_niveau: list[dict] = [defaultdict(Counter) for _ in NIVEAUX]
        self.prior = Counter()
        self.sens_constante: dict[str, Counter] = defaultdict(Counter)
        self.rang_fin = Counter()
        self.cas: list[dict] = []
        for t in taches_train:
            s = t["mutation"]["sorte"]
            sig = signature_d_erreur(t)
            self.prior[s] += 1
            for i, cles in enumerate(NIVEAUX):
                self.par_niveau[i][tuple(sig[c] for c in cles)][s] += 1
            m = t["mutation"]
            if s == "constante":
                actuel = int(m["nouveau"])
                self.sens_constante[str(min(actuel, 3))][int(m["ancien"]) - actuel] += 1
            self.cas.append({"id": t["id"], "fichier": t["fichier"], "signature": sig, "classe": classe_de(correction_attendue(t), m),
                             "sorte": s, "demarche": demarche_de(t["actions"])})

    def p_sortes(self, sig: dict, niveaux: int = len(NIVEAUX)) -> dict[str, float]:
        """P(sorte | signature) avec repli ; `niveaux` borne le nombre de niveaux lus (0 = la fréquence globale seule)."""
        total = sum(self.prior.values())
        p = {s: (self.prior[s] + 1) / (total + len(SORTES)) for s in SORTES}
        for i, cles in enumerate(NIVEAUX[:niveaux]):
            c = self.par_niveau[i].get(tuple(sig[k] for k in cles))
            if not c:
                continue
            n = sum(c.values())
            p = {s: (c[s] + self.alpha * p[s]) / (n + self.alpha) for s in SORTES}
        return p

    def p_sens_constante(self, actuel: int) -> dict[int, float]:
        c = self.sens_constante.get(str(min(actuel, 3)), Counter())
        n = sum(c.values())
        return {d: (c[d] + 1) / (n + 2) for d in (-1, 1)}


def classe_de(c: Correction, mutation: dict | None = None) -> str:
    """La classe de transformation d'une correction (ce qu'un cas résolu transpose à un autre).

    Exemple : Correction("comparaison", …, "==") au site `!=` → « comparaison:!=→== » ; constante 3 → 4 → « constante:+1 » ;
    argument → « argument_supprimé » ; condition → « condition_niée:retirer ».
    """
    if c.sorte == "comparaison":
        return f"comparaison:{c.appel or (mutation or {}).get('nouveau', '?')}→{c.valeur}"
    if c.sorte == "booléen":
        return f"booléen:→{c.valeur}"
    if c.sorte == "constante":
        actuel = int(c.appel) if c.appel else int((mutation or {}).get("nouveau", c.valeur))
        return f"constante:{int(c.valeur) - actuel:+d}"
    if c.sorte == "condition_niée":
        return f"condition_niée:{c.valeur}"
    return c.sorte


def demarche_de(actions: list[str]) -> str:
    """La démarche d'une trajectoire : la suite des sortes d'action, les lectures consécutives fondues (« lire+ »).

    Exemple : [lancer_tests, lire #e, noter hypothèse …, lire #a, lire #b, noter valeur_retenue …, <op> copier …, <op> remplacer …,
    lancer_tests, essayer, rendre fait] → « lancer_tests · lire · noter:hypothèse · lire+ · noter:valeur_retenue · op:copier ·
    op:remplacer · lancer_tests · essayer · rendre ».
    """
    sortes = []
    for a in actions:
        mots = a.split()
        s = (f"op:{mots[1]}" if mots[0] == "<op>" else f"noter:{mots[1]}" if mots[0] == "noter" else mots[0])
        if sortes and s == "lire" and sortes[-1] in ("lire", "lire+"):
            sortes[-1] = "lire+"
        else:
            sortes.append(s)
    return " · ".join(sortes)


# ═══════════════════════════════ le contexte d'une tâche ═══════════════════════════════

def contexte_de_reparation(tache: dict, comptes: Comptes) -> dict:
    """Le contexte qu'un tuteur G7 reçoit pour une tâche de réparation.

    Exemple : {"id": …, "fichier": "poc/ingestion/regles/voisinage.py", "fonction": "autre_parente.parente", "texte": <texte fautif>,
    "definition": <ast>, "hypotheses": [Correction…], "signature": {…}, "trace": [...], "test": "tests/test_voisinage.py::…",
    "comptes": comptes}.
    """
    texte = texte_fautif(tache)
    definition = definition_de_la_fonction(texte, tache["fonction"], tache["mutation"]["ligne"])
    return {"id": tache["id"], "famille": "réparation", "fichier": tache["fichier"], "fonction": tache["fonction"], "texte": texte,
            "definition": definition, "hypotheses": hypotheses_de(texte, definition), "signature": signature_d_erreur(tache),
            "trace": tache.get("trace") or [], "test": tache["but"]["nom"], "cibles": tache["cibles_pytest"], "comptes": comptes,
            "lignes": sorted({c.ligne for c in hypotheses_de(texte, definition)}), "retours": tache.get("retours", [])}


def lignes_de_la_trace(contexte: dict) -> list[int]:
    """Les lignes du fichier de la fonction que les cadres de la trace traversent, du plus profond au moins profond."""
    vues = []
    d = contexte["definition"]
    for t in contexte["trace"][:1]:
        for c in reversed(t.get("cadres", [])):
            if c["fichier"] == contexte["fichier"] and d.lineno <= c["ligne"] <= d.end_lineno and c["ligne"] not in vues:
                vues.append(c["ligne"])
    return vues


# ═══════════════════════════════ cas 3 — les hypothèses selon la signature d'erreur ═══════════════════════════════

def tuteur_sorte_par_signature(contexte: dict) -> list[Option]:
    """Cas 3 : les six sortes de mutation, rangées par P(sorte | signature d'erreur), comptée sur le train ; les sortes sans aucun site
    dans la fonction sortent de la liste (exact : on ne peut pas inverser une comparaison qui n'existe pas).

    Exemple : TypeError « F() missing N required positional argument: S » → [argument_supprimé 0.98, renvoi 0.004, …].
    Variantes (clé `variante` du contexte) : « prior » (fréquence globale, sans signature), « exception » (1 niveau), « complet » (4
    niveaux, défaut), « complet_sans_filtre » (sans le filtre des sites).
    """
    comptes: Comptes = contexte["comptes"]
    variante = contexte.get("variante", "complet")
    niveaux = {"prior": 0, "exception": 1, "complet": len(NIVEAUX), "complet_sans_filtre": len(NIVEAUX)}[variante]
    p = comptes.p_sortes(contexte["signature"], niveaux)
    possibles = {c.sorte for c in contexte["hypotheses"]}
    if variante != "complet_sans_filtre":
        p = {s: v for s, v in p.items() if s in possibles}
    total = sum(p.values()) or 1.0
    return [Option(s, v / total, "comptes") for s, v in sorted(p.items(), key=lambda x: -x[1])]


# ═══════════════════════════════ le score d'une hypothèse (cas 2, 4, 15, 19) ═══════════════════════════════

FORCE_DE_LA_TRACE = 20.0      # une ligne que la trace traverse pèse 20 fois une autre (réglé sur le train, voir le rapport)
FORCE_NOM_MORT = 6.0


def scores_des_corrections(contexte: dict, trace: bool = True, signature: bool = True, valeur: bool = True,
                           bonus_de_ligne: dict[int, float] | None = None) -> list[Option]:
    """Le score de chaque hypothèse de correction de la fonction : P(sorte | signature) / (sites de cette sorte) × poids du lieu × P(valeur
    | site).

    À quoi ça sert : la liste fermée des corrections (cas 4, 15), et, sommée par ligne, la liste des lignes (cas 2).
    Exemple (dev, la comparaison de `parente`, AssertionError « assert None == S ») : la sorte comparaison pèse 0,38 ; la fonction a 2
    comparaisons → 0,19 chacune ; la correction `!=` → `==` au site de la ligne 217 arrive première.
    Ce qu'elle fait : la sorte par le cas 3 ; le lieu ×20 si la trace traverse la ligne, × `bonus_de_ligne` (exécution, intention du
    test…) ; la valeur : constante par le sens compté (une constante 1 vient plus souvent de 0), argument et renvoi : ×6 pour un nom mort
    (écrit, jamais lu), argument : ×20 au site dont le nom appelé est dans le message « F() missing … », le rang dont le paramètre manquant
    porte le nom ; uniforme sinon.
    """
    comptes: Comptes = contexte["comptes"]
    hyps = contexte["hypotheses"]
    p_sorte = comptes.p_sortes(contexte["signature"]) if signature else {s: 1.0 for s in SORTES}
    sites_par_sorte = defaultdict(set)
    for c in hyps:
        sites_par_sorte[c.sorte].add(c.debut)
    lignes_trace = set(lignes_de_la_trace(contexte)) if trace else set()
    morts = noms_morts(contexte["definition"]) if valeur else set()
    message = (contexte["trace"][0].get("message", "") if contexte["trace"] else "")
    x = re.search(r"([\w.]+)\(\) missing \d+ required positional arguments?: '(\w+)'", message)
    appele_manquant = x.group(1).split(".")[-1] if x else None
    parametre_manquant = x.group(2) if x else None
    # poids brut de chaque valeur, normalisé par site
    brut: dict[Correction, float] = {}
    for c in hyps:
        w = 1.0
        if valeur:
            if c.sorte == "constante":
                w = comptes.p_sens_constante(int(c.appel)).get(int(c.valeur) - int(c.appel), 0.5)
            elif c.sorte in ("argument_supprimé", "renvoi"):
                nom = c.valeur.split(":", 1)[1] if c.sorte == "argument_supprimé" else c.valeur
                if nom in morts:
                    w *= FORCE_NOM_MORT
                if c.sorte == "argument_supprimé" and parametre_manquant and nom == parametre_manquant:
                    w *= 3.0
        brut[c] = w
    par_site = defaultdict(float)
    for c, w in brut.items():
        par_site[(c.sorte, c.debut)] += w
    sortie = []
    for c in hyps:
        lieu = 1.0
        if c.ligne in lignes_trace:
            lieu *= FORCE_DE_LA_TRACE
        if bonus_de_ligne:
            lieu *= bonus_de_ligne.get(c.ligne, 1.0)
        if valeur and c.sorte == "argument_supprimé" and appele_manquant and c.appel == appele_manquant:
            lieu *= FORCE_DE_LA_TRACE
        score = p_sorte.get(c.sorte, 0.0) / len(sites_par_sorte[c.sorte]) * lieu * brut[c] / par_site[(c.sorte, c.debut)]
        sortie.append(Option(c, score, "comptes"))
    total = sum(o.score for o in sortie) or 1.0
    return sorted((Option(o.valeur, o.score / total, o.source) for o in sortie), key=lambda o: -o.score)


def tuteur_corrections(contexte: dict) -> list[Option]:
    """La liste fermée des corrections rangée (signature + trace + valeur + bonus de ligne du contexte, s'il y en a)."""
    return scores_des_corrections(contexte, bonus_de_ligne=contexte.get("bonus_de_ligne"))


def par_ligne(options: list[Option]) -> list[Option]:
    """Projette une liste de corrections sur les lignes : score d'une ligne = somme des scores de ses corrections."""
    s = defaultdict(float)
    for o in options:
        s[o.valeur.ligne] += o.score
    return sorted((Option(l, v, "comptes") for l, v in s.items()), key=lambda o: (-o.score, o.valeur))


# ═══════════════════════════════ cas 2 — où chercher d'abord ═══════════════════════════════

def tuteur_lieu_ordre_du_texte(contexte: dict) -> list[Option]:
    """Témoin naïf du cas 2 : les lignes de la fonction qui portent un site, de haut en bas."""
    n = len(contexte["lignes"])
    return [Option(l, (n - i) / n, "état") for i, l in enumerate(contexte["lignes"])]


def tuteur_lieu_ordre_de_la_trace(contexte: dict) -> list[Option]:
    """Témoin « l'ordre de la trace » du cas 2 : les lignes que la trace traverse (la plus profonde d'abord), puis les autres de haut en
    bas — ce qu'un agent qui suit la trace lirait."""
    trace = lignes_de_la_trace(contexte)
    reste = [l for l in contexte["lignes"] if l not in trace]
    ordre = trace + reste
    n = len(ordre)
    return [Option(l, (n - i) / n, "exécution") for i, l in enumerate(ordre)]


def tuteur_lieu(contexte: dict) -> list[Option]:
    """Cas 2 : les lignes de la fonction rangées par la probabilité d'être fautives — la somme des scores des corrections de la ligne
    (sorte selon la signature, trace, nom mort, message « missing »), × le bonus d'exécution s'il y en a (`bonus_de_ligne` : le spectre)."""
    return par_ligne(scores_des_corrections(contexte, bonus_de_ligne=contexte.get("bonus_de_ligne")))


def tuteur_lieu_signature_seule(contexte: dict) -> list[Option]:
    """Variante du cas 2 : la signature seule, sans la trace ni les valeurs (pour voir ce que chaque source apporte)."""
    return par_ligne(scores_des_corrections(contexte, trace=False, valeur=False))


def tuteur_lieu_sans_signature(contexte: dict) -> list[Option]:
    """Variante du cas 2 : trace et valeurs, sans la signature (toutes les sortes à égalité)."""
    return par_ligne(scores_des_corrections(contexte, signature=False))


# ═══════════════════════════════ cas 2 bis — la fonction où chercher (tâches faute) ═══════════════════════════════

def tuteur_fonction_ou_chercher(contexte: dict) -> list[Option]:
    """Cas 2, au niveau de la fonction (tâches faute : le but nomme le test, pas la fonction) : les fonctions de `poc/` hors `tests/` que le
    test rouge exécute, rangées par le spectre (Ochiai : rouges qui l'exécutent / √(rouges × tous ceux qui l'exécutent)), puis par la
    profondeur d'appel la plus faible.

    Le contexte porte `spectre_fonctions` = {fonction: (rouges qui l'exécutent, verts qui l'exécutent)}, `rouges_total`, `profondeur`.
    Exemple (faute dev `_racines`) : le test rouge exécute 41 fonctions ; `_racines` n'est exécutée par aucun des 9 tests verts du
    fichier → Ochiai 1,0, rang 1 à 4 (à égalité avec les autres fonctions que seul ce test exécute).
    """
    rouges_total = max(1, contexte.get("rouges_total", 1))
    sortie = []
    for f, (rouges, verts) in contexte["spectre_fonctions"].items():
        if rouges == 0:
            continue
        ochiai = rouges / math.sqrt(rouges_total * (rouges + verts))
        sortie.append(Option(f, ochiai - 1e-3 * contexte.get("profondeur", {}).get(f, 0), "exécution"))
    return sorted(sortie, key=lambda o: (-o.score, str(o.valeur)))


def tuteur_fonction_ordre_du_solveur(contexte: dict) -> list[Option]:
    """Témoin du cas 2 bis : l'ordre où le solveur de P4 examine les fonctions (parcours en largeur du graphe d'appels depuis le test),
    lu dans ses notes « noter hypothèse #f fonction_fautive=nom »."""
    ordre = contexte["ordre_du_solveur"]
    n = len(ordre)
    return [Option(f, (n - i) / n, "historique") for i, f in enumerate(ordre)]


# ═══════════════════════════════ cas 4 — ce qui a déjà été essayé ═══════════════════════════════

def tuteur_sans_les_essais_rates(contexte: dict) -> list[Option]:
    """Cas 4 : la liste des corrections (cas 2-3) d'où sortent les essais ratés, faits « essai raté » du calque de la tâche.

    Le contexte porte `essais_rates` (liste de Correction) et `variante` :
    - « exact » : seule la correction essayée sort ;
    - « site » : tout le site essayé sort (l'essai a dit « pas ici ») ;
    - « site_si_meme_erreur » : le site sort si l'erreur après l'essai est la même qu'avant (`erreur_inchangee` : {Correction: bool}),
      sinon le site reste en tête (l'essai a touché quelque chose) ;
    - « aucun » : témoin — la liste ne change pas (un pilote sans mémoire rejoue la même).
    Exemple : essais_rates = [Correction("comparaison", 15613, "==")] → cette option disparaît ; la suivante devient première.
    """
    options = contexte.get("options_de_depart") or tuteur_corrections(contexte)
    rates = contexte.get("essais_rates", [])
    variante = contexte.get("variante", "exact")
    if variante == "aucun" or not rates:
        return list(options)
    sortie = []
    sites_rates = {(c.sorte, c.debut) for c in rates}
    inchangee = contexte.get("erreur_inchangee", {})
    sites_touches = {(c.sorte, c.debut) for c in rates if inchangee.get(c) is False}
    for o in options:
        c = o.valeur
        if c in rates:
            continue
        if variante == "site" and (c.sorte, c.debut) in sites_rates:
            continue
        if variante == "site_si_meme_erreur":
            if (c.sorte, c.debut) in sites_touches:
                sortie.append(Option(c, o.score * 100.0, "historique"))
                continue
            if (c.sorte, c.debut) in sites_rates:
                continue
        sortie.append(o)
    return sorted(sortie, key=lambda o: -o.score)


# ═══════════════════════════════ cas 5 et 18 — le cas résolu qui ressemble, l'analogie lointaine ═══════════════════════════════

def similarite(a: dict, b: dict) -> float:
    """La ressemblance de deux signatures d'erreur : exception 1, gabarit du message 2, forme de la comparaison 1, cadre dans la
    fonction 0,5, nombre de cadres égal 0,25."""
    s = 0.0
    if a["exception"] == b["exception"]:
        s += 1.0
        if a["gabarit"] == b["gabarit"]:
            s += 2.0
        if a["comparaison"] == b["comparaison"]:
            s += 1.0
    if a["atteint"] == b["atteint"]:
        s += 0.5
    if a["cadres"] == b["cadres"]:
        s += 0.25
    return s


def votes_des_cas_resolus(contexte: dict, k: int = 15, pool: list[dict] | None = None) -> Counter:
    """Les classes de transformation des k cas résolus les plus ressemblants, pondérées par la ressemblance.

    `pool` : les cas résolus admis (par défaut tous ceux du train ; « lointain » : ceux d'un autre paquet de `poc/`)."""
    cas = pool if pool is not None else contexte["comptes"].cas
    sig = contexte["signature"]
    notes = sorted(((similarite(sig, c["signature"]), i) for i, c in enumerate(cas)), key=lambda x: -x[0])[:k]
    votes = Counter()
    for s, i in notes:
        votes[cas[i]["classe"]] += math.exp(s)
    return votes


def tuteur_cas_resolu_classe(contexte: dict) -> list[Option]:
    """Cas 5 (classe) : la transformation à faire, votée par les cas résolus du train les plus ressemblants (k plus proches par la
    signature d'erreur), restreinte aux classes qui ont un site dans la fonction.

    Exemple : AssertionError « assert None == S » ; les 15 cas les plus proches votent « comparaison:!=→== » (6), « condition_niée:retirer »
    (4)… ; une fonction sans `!=` n'a pas l'option « comparaison:!=→== ».
    Variante « frequence » (témoin) : la fréquence globale des classes au train, sans ressemblance.
    """
    possibles = Counter(classe_de(c) for c in contexte["hypotheses"])
    if contexte.get("variante") == "frequence":
        votes = Counter(c["classe"] for c in contexte["comptes"].cas)
    else:
        votes = votes_des_cas_resolus(contexte, pool=contexte.get("pool"))
    sortie = [Option(k, votes.get(k, 0.0) + 1e-6, "historique") for k in possibles]
    total = sum(o.score for o in sortie) or 1.0
    return sorted((Option(o.valeur, o.score / total, o.source) for o in sortie), key=lambda o: -o.score)


def tuteur_cas_resolu(contexte: dict) -> list[Option]:
    """Cas 5 (correction précise) : les hypothèses de la fonction, dont la sorte est pondérée par le vote des cas résolus qui ressemblent
    (la classe de transformation, avec son sens : « !=→== » ne vaut que pour les `!=`) au lieu des comptes par signature ; lieu et valeur
    comme le cas 2."""
    votes = votes_des_cas_resolus(contexte, pool=contexte.get("pool"))
    base = {o.valeur: o.score for o in scores_des_corrections(contexte, signature=False)}
    classes = Counter(classe_de(c) for c in contexte["hypotheses"])
    total_votes = sum(votes.values()) or 1.0
    sortie = []
    for c, s in base.items():
        k = classe_de(c)
        sortie.append(Option(c, s * (votes.get(k, 0.0) / total_votes + 1e-4) / max(1, classes[k]) * classes[k], "historique"))
    total = sum(o.score for o in sortie) or 1.0
    return sorted((Option(o.valeur, o.score / total, o.source) for o in sortie), key=lambda o: -o.score)


def paquet_de(chemin: str) -> str:
    """Le paquet de `poc/` d'un fichier (« poc/ingestion/regles/x.py » → « ingestion »)."""
    parties = chemin.split("/")
    return parties[1] if len(parties) > 2 else ""


def tuteur_demarche_analogue(contexte: dict) -> list[Option]:
    """Cas 18 : la démarche (la suite des sortes d'action du solveur) des cas résolus les plus ressemblants pris dans un AUTRE paquet de
    `poc/` (autre projet) ou une autre famille (`pool`), pondérée par la ressemblance.

    Exemple : une TypeError « missing … argument » dans `mesures/` → la démarche des réparations d'argument de `code_python/` :
    « lancer_tests · lire · noter:hypothèse · lire+ · noter:valeur_retenue · op:créer · op:copier · op:remplacer · lancer_tests · essayer ·
    rendre ».
    """
    cas = contexte.get("pool") or contexte["comptes"].cas
    sig = contexte["signature"]
    notes = sorted(((similarite(sig, c["signature"]), i) for i, c in enumerate(cas)), key=lambda x: -x[0])[:contexte.get("k", 15)]
    votes = Counter()
    for s, i in notes:
        votes[cas[i]["demarche"]] += math.exp(s)
    total = sum(votes.values()) or 1.0
    return [Option(d, v / total, "historique") for d, v in votes.most_common()]


# ═══════════════════════════════ cas 14 — l'entrée qui sépare deux hypothèses ═══════════════════════════════

def tuteur_test_qui_separe(contexte: dict) -> list[Option]:
    """Cas 14 : pour deux corrections candidates A et B, les tests à lancer, rangés par la chance de donner deux verdicts différents.

    Le contexte porte `tests` (les tests des fichiers visés), `rouges` (rouges sur le texte fautif), `couverture` ({test: lignes de la
    fonction qu'il exécute}, par l'exécution du texte fautif), `lignes_ab` (les lignes des deux sites), `nom_fonction`, `appels_directs`
    ({test: le corps du test appelle-t-il la fonction}).
    Score : un test qui n'exécute aucun des deux sites ne peut pas les séparer (sorti de la liste, exact si la couverture est connue) ;
    puis rouge sur le texte fautif ×10, appel direct ×3, exécute les deux sites ×2.
    Variante « temoin » : tous les tests, dans l'ordre du fichier.
    """
    tests = contexte["tests"]
    if contexte.get("variante") == "temoin":
        n = len(tests)
        return [Option(t, (n - i) / n, "état") for i, t in enumerate(tests)]
    rouges = set(contexte.get("rouges", []))
    couverture = contexte.get("couverture")
    lignes = set(contexte.get("lignes_ab", []))
    sortie = []
    for i, t in enumerate(tests):
        s = 1.0
        if couverture is not None:
            vues = set(couverture.get(t, ())) & lignes
            if not vues:
                continue
            if len(vues) == len(lignes):
                s *= 2.0
        if t in rouges:
            s *= 10.0
        if contexte.get("appels_directs", {}).get(t):
            s *= 3.0
        sortie.append(Option(t, s - 1e-6 * i, "exécution"))
    return sorted(sortie, key=lambda o: -o.score)


# ═══════════════════════════════ cas 15 — l'avocat du contraire ═══════════════════════════════

def tuteur_avocat_du_contraire(contexte: dict) -> list[Option]:
    """Cas 15 : pour la correction choisie (la première de la liste), la meilleure correction concurrente, et le test qui les départage.

    Rend une liste de deux options : [choix, contraire] ; la valeur de chaque option est la Correction ; le contexte reçoit
    `fait_qui_departage` (le premier test du cas 14 pour ce couple) quand les tests sont connus.
    Variantes (`variante`) : « suivante » (le contraire est la deuxième de la liste), « autre_site » (la meilleure à un autre site),
    « autre_sorte » (la meilleure d'une autre sorte).
    Exemple : choix « comparaison:!=→== l. 217 » ; contraire « autre_site » : « condition_niée:retirer l. 214 ».
    """
    options = contexte.get("options_de_depart") or tuteur_corrections(contexte)
    if not options:
        return []
    choix = options[0]
    variante = contexte.get("variante", "autre_site")
    for o in options[1:]:
        c = o.valeur
        if variante == "suivante" or (variante == "autre_site" and (c.sorte, c.debut) != (choix.valeur.sorte, choix.valeur.debut)) \
                or (variante == "autre_sorte" and c.sorte != choix.valeur.sorte):
            return [choix, Option(c, o.score, o.source)]
    return [choix]


# ═══════════════════════════════ cas 17 — changer de point de vue ═══════════════════════════════

MOTS_VIDES = {"test", "le", "la", "les", "de", "du", "des", "un", "une", "et", "si", "a", "en", "au", "aux", "est", "sur", "par",
              "pas", "ne", "qui", "que", "the", "of", "to", "is", "and", "in", "self", "none", "true", "false", "return"}


def mots_de(texte: str) -> list[str]:
    """Les mots d'un identifiant ou d'une ligne : découpe sur `_`, la casse, ce qui n'est pas une lettre ; minuscules, sans les mots
    vides ni ceux de moins de 3 lettres. Exemple : « test_une_autre_parente_accolee » → [autre, parente, accolee]."""
    texte = re.sub(r"([a-zà-ÿ])([A-Z])", r"\1 \2", texte)
    return [m for m in re.split(r"[^0-9A-Za-zÀ-ÿ]+", texte.lower()) if len(m) >= 3 and m not in MOTS_VIDES]


def tuteur_intention_du_test(contexte: dict) -> list[Option]:
    """Cas 17 (a) : changer de point de vue — lire l'intention du test (son nom, ses valeurs attendues) et la chercher dans les lignes de la
    fonction.

    Score d'une ligne = Σ idf des mots du nom du test et des chaînes de l'assertion (`'brother'`) présents dans la ligne (mots des
    identifiants, des chaînes, des nombres) ; l'idf est calculé sur les lignes de la fonction (un mot présent partout ne dit rien).
    Variante « combine » : ce score multiplie celui du cas 2 (× (1 + score)).
    Exemple : `test_le_pere_de_la_mere_n_est_pas_le_pere` → mots {pere, mere} ; la ligne `if relation == "mother"` ne les contient pas
    (anglais) : 0 — l'intention aide quand le test et le code parlent la même langue.
    """
    texte = contexte["texte"].splitlines()
    d = contexte["definition"]
    nom_test = contexte["test"].split("::")[-1].split("[")[0]
    mots = Counter(mots_de(nom_test))
    for t in contexte["trace"][:1]:
        comp = t.get("comparaison") or {}
        for cote in ("droite", "gauche"):
            for chaine in re.findall(r"'([^']{1,40})'", comp.get(cote, "") or ""):
                for m in mots_de(chaine):
                    mots[m] += 1
    lignes = {l: set(mots_de(texte[l - 1])) for l in range(d.lineno, d.end_lineno + 1) if l - 1 < len(texte)}
    df = Counter(m for ms in lignes.values() for m in ms)
    n = max(1, len(lignes))
    score = {l: sum(math.log(1 + n / df[m]) * k for m, k in mots.items() if m in lignes.get(l, ())) for l in contexte["lignes"]}
    if contexte.get("variante") == "combine":
        base = {o.valeur: o.score for o in tuteur_lieu(contexte)}
        return sorted((Option(l, base.get(l, 0.0) * (1.0 + score[l]), "état") for l in contexte["lignes"]), key=lambda o: (-o.score, o.valeur))
    m = len(contexte["lignes"])
    return sorted((Option(l, score[l] + (m - i) / m * 1e-3, "état") for i, l in enumerate(contexte["lignes"])),
                  key=lambda o: (-o.score, o.valeur))


def tuteur_appelants(contexte: dict) -> list[Option]:
    """Cas 17 (b) : changer de point de vue — regarder les appelants : avec quelles valeurs la fonction est appelée par le test rouge, et
    lesquelles de ses lignes ces valeurs atteignent.

    Le contexte porte `appels_rouges` / `appels_verts` : pour la fonction, la liste des lignes exécutées par appel venant d'un test rouge /
    vert (exécution du texte fautif). Score d'une ligne : part des appels rouges qui l'exécutent − part des appels verts qui l'exécutent
    (une ligne que seuls les appels du test rouge atteignent est suspecte), × le score du cas 2 (variante « combine », défaut).
    Exemple : `parente(k)` appelée 3 fois par le test rouge (k = 10) et 12 fois par les verts ; la ligne 217 n'est exécutée que pour k = 10.
    """
    rouges = contexte.get("appels_rouges") or []
    verts = contexte.get("appels_verts") or []
    if not rouges:
        return tuteur_lieu(contexte) if contexte.get("variante", "combine") == "combine" else []
    base = {o.valeur: o.score for o in tuteur_lieu(contexte)}
    sortie = []
    for l in contexte["lignes"]:
        pr = sum(1 for a in rouges if l in a) / len(rouges)
        pv = sum(1 for a in verts if l in a) / len(verts) if verts else 0.0
        s = max(0.0, pr - pv) + 0.05 * pr
        if contexte.get("variante", "combine") == "combine":
            s = base.get(l, 0.0) * (0.2 + s)
        sortie.append(Option(l, s, "exécution"))
    return sorted(sortie, key=lambda o: (-o.score, o.valeur))


# ═══════════════════════════════ cas 19 — le raisonnement à rebours ═══════════════════════════════

def tranche_arriere(definition: ast.AST, depart: list[int]) -> dict[int, int]:
    """La tranche arrière par les noms : depuis les lignes `depart`, les lignes qui écrivent un nom que ces lignes lisent, puis ainsi de
    suite ; rend {ligne: distance} (0 pour les lignes de départ). Approximation par noms seuls (sans ordre ni alias), lignes des sites
    seulement."""
    ecrit, lit = defaultdict(set), defaultdict(set)
    for n in noeuds_de_la_fonction(definition):
        if isinstance(n, ast.Name) and hasattr(n, "lineno"):
            (ecrit if isinstance(n.ctx, ast.Store) else lit)[n.lineno].add(n.id)
    # les conditions qui gardent une ligne : un `if` / `while` dont le corps contient la ligne
    gardes = defaultdict(set)
    for n in noeuds_de_la_fonction(definition):
        if isinstance(n, (ast.If, ast.While, ast.For)):
            for x in ast.walk(n):
                if hasattr(x, "lineno") and x.lineno != n.lineno:
                    gardes[x.lineno].add(n.lineno)
    for n in noeuds_de_la_fonction(definition):
        if isinstance(n, (ast.If, ast.While)):
            for x in ast.walk(n.test):
                if isinstance(x, ast.Name):
                    lit[n.lineno].add(x.id)
    distance = {l: 0 for l in depart}
    frontiere = list(depart)
    while frontiere:
        suivante = []
        for l in frontiere:
            for g in gardes.get(l, ()):
                if g not in distance:
                    distance[g] = distance[l] + 1
                    suivante.append(g)
            for nom in lit.get(l, ()):
                for l2, noms in ecrit.items():
                    if nom in noms and l2 not in distance:
                        distance[l2] = distance[l] + 1
                        suivante.append(l2)
        frontiere = suivante
    return distance


def tuteur_a_rebours(contexte: dict) -> list[Option]:
    """Cas 19 : partir de la valeur attendue par le test et remonter vers les nœuds qui peuvent la produire.

    Ce qui est lu : la comparaison de la trace (obtenu à gauche, attendu à droite). Les lignes de départ : les `return` de la fonction (la
    valeur obtenue sort par là) ; puis la tranche arrière (qui écrit ce que le `return` lit, qui garde le `return`), score 1 / (1 +
    distance). Bonus : obtenu None et attendu non None → les `return` sans valeur et les conditions qui les gardent ; attendu ou obtenu
    booléen → les conditions et comparaisons ; attendu entier → les constantes à ± 1 de l'attendu ou de l'obtenu.
    Variante « valeur_observee » : la ligne de la fonction où la valeur obtenue apparaît pour la première fois dans l'exécution
    (`premiere_ligne_de_la_valeur`, par le traceur) part avec la distance 0.
    Variante « combine » (défaut) : × le score du cas 2.
    """
    d = contexte["definition"]
    comp = (contexte["trace"][0].get("comparaison") if contexte["trace"] else None) or {}
    obtenu, attendu = comp.get("gauche"), comp.get("droite")
    retours = [n.lineno for n in noeuds_de_la_fonction(d) if isinstance(n, ast.Return)]
    depart = list(retours)
    if contexte.get("premiere_ligne_de_la_valeur"):
        depart = [contexte["premiere_ligne_de_la_valeur"]] + depart
    dist = tranche_arriere(d, depart) if depart else {}
    bonus = defaultdict(lambda: 1.0)
    to, ta = type_de_valeur(obtenu), type_de_valeur(attendu)
    for n in noeuds_de_la_fonction(d):
        if not hasattr(n, "lineno"):
            continue
        if to == "None" and ta != "None" and isinstance(n, ast.Return) and n.value is None:
            bonus[n.lineno] *= 3.0
        if "bool" in (to, ta) and isinstance(n, (ast.Compare, ast.BoolOp, ast.If)):
            bonus[n.lineno] *= 2.0
        if ta == "int" and isinstance(n, ast.Constant) and type(n.value) is int:
            for v in (attendu, obtenu):
                try:
                    if abs(n.value - int(v)) == 1:
                        bonus[n.lineno] *= 2.0
                except (TypeError, ValueError):
                    pass
    # « appel fautif » : l'appel de la fonction qui a rendu la valeur obtenue n'a exécuté que ces lignes — la ligne mutée en est
    # forcément (elle a changé ce qu'il rend) ; les conditions qu'il a évaluées sont les premières suspectes (le contrôle, pas la valeur)
    appel = contexte.get("lignes_de_l_appel_fautif")
    if appel:
        conditions = {n.lineno for n in noeuds_de_la_fonction(d) if isinstance(n, (ast.If, ast.While, ast.Compare, ast.BoolOp, ast.IfExp))}
        for l in contexte["lignes"]:
            bonus[l] *= (2.0 if l in conditions else 1.0) if l in appel else 0.05
    score = {l: (1.0 / (1 + dist[l]) if l in dist else 0.05) * bonus[l] for l in contexte["lignes"]}
    if contexte.get("variante", "combine") == "combine":
        base = {o.valeur: o.score for o in tuteur_lieu(contexte)}
        score = {l: base.get(l, 0.0) * s for l, s in score.items()}
    return sorted((Option(l, s, "état") for l, s in score.items()), key=lambda o: (-o.score, o.valeur))


# ═══════════════════════════════ cas 16 — réduire le cas qui échoue ═══════════════════════════════

def instructions_utiles(test: ast.FunctionDef, ligne_assert: int) -> set[int]:
    """Les indices des instructions du corps du test dont dépend l'assertion qui échoue (tranche arrière par les noms) ; l'assertion
    comprise."""
    corps = test.body
    cible = next((i for i, s in enumerate(corps) if s.lineno <= ligne_assert <= s.end_lineno), len(corps) - 1)
    lus = {n.id for n in ast.walk(corps[cible]) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}
    garde = {cible}
    for i in range(cible - 1, -1, -1):
        s = corps[i]
        ecrits = {n.id for n in ast.walk(s) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
        # une instruction sans écriture de nom mais qui appelle une méthode sur un nom lu (`x.append(…)`) le modifie
        modifies = {n.func.value.id for n in ast.walk(s) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                    and isinstance(n.func.value, ast.Name)}
        if (ecrits | modifies) & lus:
            garde.add(i)
            lus |= {n.id for n in ast.walk(s) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}
    return garde


def tuteur_reduction(contexte: dict) -> list[Option]:
    """Cas 16 : les réductions du test rouge à essayer (chaque option = l'ensemble des indices d'instructions GARDÉES du corps du test),
    rangées pour que la première qui échoue encore soit la plus petite possible.

    Le contexte porte `test_ast` (la définition du test) et `ligne_assert` (la ligne qui échoue, lue dans la trace).
    Options : (1) la tranche arrière de l'assertion (instructions dont elle dépend), (2) l'assertion qui échoue seule avec la tranche, sans
    les autres assertions, (3) les moitiés de la réduction par moitiés (garder la première moitié + l'assertion, garder la seconde), (4)
    retirer une instruction hors tranche à la fois. Score : petite taille et respect de la tranche d'abord.
    Variante « moities » (témoin) : la réduction par moitiés classique (ddmin, premier tour) sans la tranche.
    Exemple : un test de 9 instructions dont l'assertion fautive est la 6ᵉ et dépend des 1ʳᵉ et 3ᵉ → [{0, 2, 5}, …].
    """
    test = contexte["test_ast"]
    n = len(test.body)
    tous = frozenset(range(n))
    cible = next((i for i, s in enumerate(test.body) if s.lineno <= contexte["ligne_assert"] <= s.end_lineno), n - 1)
    candidats: dict[frozenset, float] = {}
    moitie = max(1, (cible + 1) // 2)
    premiere = frozenset(range(0, moitie)) | {cible}
    seconde = frozenset(range(moitie, cible + 1))
    if contexte.get("variante") == "moities":
        for i, k in enumerate((seconde, premiere, frozenset(range(cible + 1)))):
            candidats.setdefault(frozenset(k), 1.0 - 0.1 * i)
    else:
        tranche = frozenset(instructions_utiles(test, contexte["ligne_assert"]))
        candidats[tranche] = 1.0
        for i in sorted(tous - tranche):
            if i < cible:
                candidats.setdefault(frozenset(range(cible + 1)) - {i}, 0.3)
        candidats.setdefault(seconde | tranche, 0.5)
        candidats.setdefault(premiere | tranche, 0.45)
        candidats.setdefault(frozenset(range(cible + 1)), 0.2)
    return sorted((Option(k, s - 1e-3 * len(k), "état") for k, s in candidats.items()), key=lambda o: -o.score)


def test_reduit(texte_test: str, nom_test: str, gardees: frozenset) -> str | None:
    """Le texte du fichier de test où le corps de `nom_test` ne garde que les instructions `gardees` (indices) ; rien si introuvable."""
    arbre = ast.parse(texte_test)
    for n in ast.walk(arbre):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == nom_test:
            n.body = [s for i, s in enumerate(n.body) if i in gardees] or [ast.Pass()]
            return ast.unparse(arbre)
    return None


# ═══════════════════════════════ cas 20 — la bissection dans l'historique ═══════════════════════════════

def tuteur_bissection(contexte: dict) -> list[Option]:
    """Cas 20 : dans un historique de N versions où le test passait à la version 0 et échoue à la version N, la version à tester d'abord.

    Le contexte porte `versions` : une liste de N éditions, chacune {fichier, fonction, sorte}, et `test` (le test rouge), `atteintes`
    (les fichiers que le fichier de test importe, directement ou non), `p_sorte` (P(sorte | signature) du cas 3).
    Options : les versions 1..N (la version k = « les k premières éditions »), score = probabilité que l'édition k soit la coupable :
    P ∝ (1 si son fichier est atteint par le test, 0,02 sinon) × (3 si le test nomme sa fonction ou son fichier) × P(sorte | signature).
    Variante « milieu » (témoin, la bissection classique) : la version du milieu d'abord, puis les quarts…
    Exemple : 16 éditions dont une seule touche un fichier que `tests/test_voisinage.py` importe → cette version arrive première avec
    ~0,9.
    """
    versions = contexte["versions"]
    n = len(versions)
    if contexte.get("variante") == "milieu":
        ordre, intervalles = [], [(1, n)]
        while intervalles:
            a, b = intervalles.pop(0)
            if a > b:
                continue
            m = (a + b) // 2
            ordre.append(m)
            intervalles += [(a, m - 1), (m + 1, b)]
        return [Option(k, (n - i) / n, "historique") for i, k in enumerate(ordre)]
    atteintes = contexte.get("atteintes", set())
    p_sorte = contexte.get("p_sorte", {})
    nom_test = contexte["test"]
    sortie = []
    for k, e in enumerate(versions, start=1):
        p = 1.0 if e["fichier"] in atteintes else 0.02
        module = Path(e["fichier"]).stem
        if module in nom_test or e["fonction"].split(".")[-1] in nom_test:
            p *= 3.0
        p *= p_sorte.get(e["sorte"], 1.0 / len(SORTES))
        sortie.append(Option(k, p, "historique"))
    total = sum(o.score for o in sortie) or 1.0
    return sorted((Option(o.valeur, o.score / total, o.source) for o in sortie), key=lambda o: -o.score)


def sondes_de_bissection(probabilites: list[float], coupable: int, ponderee: bool = True) -> int:
    """Le nombre de lancements de tests pour trouver la coupable (versions 1..N, la version k échoue ssi k ≥ coupable).

    `ponderee` : la sonde coupe la masse de probabilité en deux (bissection pondérée) ; sinon elle coupe l'intervalle en deux.
    Exemple : N = 16, uniforme → 4 sondes ; une coupable à 0,9 placée en tête → 1 ou 2 sondes (la sonde k-1 puis k).
    """
    a, b = 1, len(probabilites)        # la coupable est dans [a, b]
    sondes = 0
    while a < b:
        if ponderee:
            masse = probabilites[a - 1:b]
            total = sum(masse) or 1.0
            cumul, m = 0.0, a
            for i, p in enumerate(masse):
                cumul += p
                if cumul >= total / 2:
                    m = a + i
                    break
            m = min(max(m, a), b - 1)
        else:
            m = (a + b) // 2
        sondes += 1
        if m >= coupable:                 # la version m échoue : la coupable est ≤ m
            b = m
        else:
            a = m + 1
    return sondes
