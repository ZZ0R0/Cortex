"""I6 de PLAN-RAISONNEMENT : choisir entre les programmes verts d'une tâche par l'accord de leurs comportements.

INTERFACE (pour l'assemblage) :
    from code_sachable.accord import choisir_vert, BacQuiContinue
    choix = choisir_vert(tache, verts, bac)            # verts : liste de textes ou de {"programme", "essayes", "logp"}
    choix["programme"]                                  # le vert à rendre ; None si `verts` est vide
  Pour obtenir TOUS les verts d'une recherche qui s'arrête au premier (recherche d'I2, `recherche_valeurs.solveur_valeurs`) :
    b = BacQuiContinue(bac); moteur.resoudre(tache, b, tache["tests"]); verts = b.verts      # [{"essayes", "programme", "logp"}]
  Pour le solveur de l'énoncé (`enonce.solveur_enonce`) : `moteur.verts_max = 10**9`, puis `moteur.resoudre(...)["verts"]`.
  OPTION QUI L'ACTIVE : `regle=` de `choisir_vert` (la commande `mesurer` calcule toutes les règles de `REGLES`). `regle="premier"` = le comportement
  d'avant (premier vert). Règle par défaut `REGLE_PAR_DEFAUT` = « batterie » : (1) la BATTERIE (`batterie`, section 2 bis) — des
  assertions que le système écrit lui-même depuis l'énoncé et les 3 tests visibles (type de la sortie, permutation, ordre croissant ou
  selon une clé nommée, sans doublon, appartenance, minimum / maximum, compte ≥ 0, casse) — vérifiée sur ~110 entrées tirées ; seuls
  restent les verts qui la contredisent le moins, puis ceux dont les sorties ont la sorte attendue ; (2) parmi eux, l'ACCORD
  (« accord_formes_relecteur ») : le groupe de comportement qui a le plus de variantes d'écriture distinctes, à égalité celui dont un
  programme emploie le plus de noms de l'énoncé, puis le plus tôt trouvé ; dans le groupe, le plus simple. Variante :
  `regle="batterie_<règle>"` pour une autre suite après la batterie. Coût : un vert = ~110 appels dans le bac (~0,05 à 0,5 s par
  vert) ; mesurer un ensemble de verts : `python -m code_sachable.accord mesurer --verts <fichier> --nom <nom>`.

De quoi il s'agit. Un programme est **vert** quand il passe les 3 assertions visibles de la tâche ; il est **juste** quand le juge strict
de C4c (`juge_strict.py`, ~260 entrées, comparaison à la référence) le dit égal à la référence. Plus de la moitié des verts sont faux
(C4c, I2 : 56 %). La recherche (le solveur de l'énoncé, ou la recherche par les valeurs d'I2) s'arrête au premier vert. Ici elle continue
jusqu'au budget, garde tous les verts distincts, et le choix se fait SANS la référence (on ne l'a pas au moment de répondre) :

1. **les entrées tirées sans la référence** (`entrees_sans_reference`) : le générateur du juge strict (`juge_strict.entrees_generees`)
   appliqué aux SEULES assertions visibles (les assertions « challenge » et les exemples cachés sont retirés de la copie de la tâche), avec
   une autre graine ; on garde les appels, jamais une sortie. MBPP 12 (`sort_matrix(M)`) : `sort_matrix([[1, 2, 3], [2, 4, 5], [4, 5],
   [1, 1, 1]])`, une matrice dont une ligne a 2 éléments ;
2. **le comportement d'un vert** (`comportements`) = la liste de ses sorties sur ces entrées, chaque sortie ramenée à une clé
   (`cle_de_sortie` : `True` et `1` ont la même clé, comme pour `==` ; une exception, quelle qu'elle soit, a la clé « ! ») ;
3. **le groupe** = les verts de même comportement ; le choix (`choisir`) prend **le groupe le plus nombreux** (ou de plus grand poids :
   score de la recherche, probabilité du critique de C4c), puis **le plus simple du groupe** (le moins de nœuds d'arbre, puis le premier
   trouvé). Variantes : écarter d'abord les verts dont les sorties n'ont pas la sorte attendue (des entiers 0, 1, 2… quand les assertions
   attendent `True` / `False`), et ceux qui recopient un littéral des tests absent de l'énoncé (`383` dans `return x // 383`).

Cas réel, MBPP 12 (« trier une matrice selon la somme de ses lignes »), solveur de l'énoncé, 1 000 programmes : 9 verts ; 5 rendent les
lignes triées par leur version triée (`sorted(M, key=sorted)`, faux), 4 par leur somme (`sorted(M, key=sum)`, juste) ; sur l'entrée tirée
`[[1, 2, 3], [2, 4, 5], [4, 5], [1, 1, 1]]` les deux groupes se séparent (`[…, [4, 5], [2, 4, 5]]` contre `[…, [2, 4, 5], [4, 5]]`). Le
groupe le plus nombreux est le faux : l'accord seul ne tranche pas ce cas (voir le rapport).

La collecte des verts de la recherche d'I2 (`recherche_valeurs.solveur_valeurs`) se fait sans toucher à son code : le bac lui est passé
derrière `BacQuiContinue`, qui exécute les tests sans arrêt au premier vert, relève chaque vert (avec le log-score du programme partiel,
lu dans le lot de la boucle appelante) et le rend à la recherche comme « rouge » ; la recherche continue donc jusqu'au budget, dans le
même ordre qu'avant son premier vert.

Commandes (depuis `poc/`) :
    ./lancer.sh ../.venv/bin/python -m code_sachable.accord collecter --source valeurs --budget 1000 --seulement-verts-de <fichier I2>
    ./lancer.sh ../.venv/bin/python -m code_sachable.accord mesurer --verts <fichier de verts> --nom <nom>
"""

from __future__ import annotations

import argparse
import ast
import json
import math
import re as _re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parent.parent
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

DONNEES = RACINE_POC / "data" / "raisonnement" / "i6-accord"
ENTREES_TIREES = 100         # appels tirés par tâche (plus les appels des tests visibles et leurs voisins)
DELAI_COMPORTEMENT = 0.5     # secondes par appel quand un vert est exécuté sur les entrées tirées
BUDGETS = (10, 100, 1000, 10_000)
JUGES_MAX_PAR_TACHE = 80     # au-delà, seuls les représentants des groupes (premier et plus simple) sont jugés pour le plafond


# ═══════════════════════════════ 1. les entrées tirées sans la référence ═══════════════════════════════

def entrees_sans_reference(tache: dict, n: int = ENTREES_TIREES) -> list[tuple[str, str]]:
    """À quoi ça sert : donner des entrées où deux verts peuvent se séparer, sans rien lire que le solveur ne voie.
    Exemple : MBPP 45 (`get_gcd([2, 4, 6, 8, 16])` dans un test visible) → `get_gcd([2, 4, 6, 8, 16])` (test),
    `get_gcd([16, 8, 6, 4, 2])` (voisin), `get_gcd([2, 12, 6, 8])` (proche), `get_gcd([-311, 0, 847])` (large).
    Ce qu'elle fait : appelle le générateur du juge strict sur une copie de la tâche sans assertions cachées ni exemples cachés, graine
    = identifiant de la tâche suivi de « #i6 » ; rend [(texte de l'appel, niveau)]."""
    from code_sachable.juge_strict import entrees_generees
    copie = dict(tache, id=str(tache["id"]) + "#i6", tests_caches=[], exemples_docstring=[])
    try:
        return entrees_generees(copie, visees=n)
    except Exception:  # noqa: BLE001 — un générateur qui échoue : seules les entrées des tests restent (aucune ici)
        return []


# ═══════════════════════════════ 2. le comportement d'un vert ═══════════════════════════════

def _canon(v, p: int = 0):
    """La forme d'une valeur pour l'égalité de Python : `True` → 1, `2.0` → 2, les flottants à 9 chiffres, un ensemble trié, un dictionnaire
    trié ; une liste et un n-uplet restent distincts (`[1, 2] != (1, 2)`)."""
    if p > 30:
        return ("profond",)
    if isinstance(v, bool):
        return int(v)
    if isinstance(v, float):
        if math.isnan(v):
            return "nan"
        if math.isinf(v):
            return "inf" if v > 0 else "-inf"
        w = float(f"{v:.9g}")
        return int(w) if w.is_integer() and abs(w) < 1e15 else w
    if isinstance(v, complex):
        return ("c", _canon(v.real, p + 1), _canon(v.imag, p + 1)) if v.imag else _canon(v.real, p + 1)
    if isinstance(v, list):
        return ("L",) + tuple(_canon(x, p + 1) for x in v)
    if isinstance(v, tuple):
        return ("T",) + tuple(_canon(x, p + 1) for x in v)
    if isinstance(v, (set, frozenset)):
        return ("S",) + tuple(sorted(repr(_canon(x, p + 1)) for x in v))
    if isinstance(v, dict):
        return ("D",) + tuple(sorted((repr(_canon(k, p + 1)), repr(_canon(x, p + 1))) for k, x in v.items()))
    return v


def cle_de_sortie(etat: str, texte: str) -> str:
    """À quoi ça sert : dire si deux verts rendent « la même chose » sur une entrée.
    Exemple : (« valeur », « True ») et (« valeur », « 1 ») → la même clé « 1 » ; (« exception », « ZeroDivisionError ») → « ! ».
    Ce qu'elle fait : relit le littéral rendu par le bac et le ramène à `_canon` ; une exception, un délai ou un programme qui ne s'exécute
    pas → « ! » ; une valeur qui n'est pas un littéral → « ? » suivi de son type."""
    from code_sachable.juge_strict import _relire
    if etat == "valeur":
        try:
            return repr(_canon(_relire(texte)))
        except Exception:  # noqa: BLE001 — une valeur qu'on ne sait pas ramener : son texte
            return texte
    if etat == "non_littéral":
        return "?" + str(texte)
    return "!"


def sorte_de_sortie(etat: str, texte: str) -> str:
    """La sorte d'une sortie pour le filtre de type : « bool », « nombre », « str », « list »… (comme `critique._sorte_de_valeur`), « ! »
    pour une exception, « ? » pour une valeur non littérale. Exemple : (« valeur », « 84105103 ») → « nombre »."""
    from code_sachable.critique import _sorte_de_valeur
    from code_sachable.juge_strict import _relire
    if etat == "valeur":
        return _sorte_de_valeur(_relire(texte))
    return "?" if etat == "non_littéral" else "!"


def comportements(tache: dict, programmes: list[str], bac, entrees: list[tuple[str, str]] | None = None) -> dict:
    """À quoi ça sert : le tableau qui permet de grouper les verts.
    Exemple : MBPP 20, `return x // 383` sur `is_woodall(32212254719)` → clé « 84105103 », sorte « nombre ».
    Ce qu'elle fait : exécute chaque programme dans le bac (`juge_strict._executer`, 0,5 s par appel) sur les entrées tirées sans la
    référence ; rend {"appels", "niveaux", "cles": [[clé par entrée] par programme], "sortes": [[sorte par entrée] par programme]}."""
    from code_sachable.juge_strict import _executer
    if entrees is None:
        entrees = entrees_sans_reference(tache)
    appels = [a for a, _ in entrees]
    cles, sortes, valeurs = [], [], []
    for p in programmes:
        res = _executer(bac, (tache.get("setup") or "") + "\n" + p, appels, DELAI_COMPORTEMENT) if appels else []
        cles.append([cle_de_sortie(e, x) for e, x in res])
        sortes.append([sorte_de_sortie(e, x) for e, x in res])
        valeurs.append([x if e == "valeur" else None for e, x in res])
    return {"appels": appels, "niveaux": [n for _, n in entrees], "cles": cles, "sortes": sortes, "valeurs": valeurs}


# ═══════════════════════════════ 2 bis. la batterie : des assertions écrites par le système lui-même ═══════════════════════════════
#
# De quoi il s'agit. Les 3 assertions visibles ne disent la sortie que sur 3 entrées. L'énoncé dit plus : « sort … in ascending order
# according to the sum of its rows » (MBPP 12) promet, pour TOUTE entrée, une sortie qui contient les mêmes lignes et dont les sommes
# de lignes croissent. Une **propriété** est une telle promesse, vérifiable sans connaître la sortie juste. La **batterie** d'une tâche =
# les propriétés (a) qu'un mot de l'énoncé annonce et (b) que les 3 couples visibles (entrée, sortie attendue) vérifient tous (au moins
# 2 où elle s'applique) ; (b) écarte une propriété mal annoncée : MBPP 12, « ordre croissant des lignes » (ordre lexicographique) est
# annoncée par « ascending » mais fausse sur le 3ᵉ test (`[[2, 1, 4], [6, 4, 3], [5, 8, 9]]`), donc retirée ; « croissant selon sum »
# vérifie les trois, donc gardée. Chaque propriété est ensuite vérifiée sur la sortie de chaque vert pour chaque entrée tirée : une
# **violation** = une entrée où le vert rend une valeur qui la contredit. MBPP 12 : `sorted(M, key=sorted)` sur
# `[[6, 17, -5], [14, -17, 20, -8, -14], [-12]]` rend des lignes de sommes 18, −5, −12 : violation de « croissant selon sum ».
# La batterie s'écrit aussi en assertions Python lisibles (`assertions_de_la_batterie`), par exemple
# `assert all(sum(a) <= sum(b) for a, b in zip(r, r[1:]))` avec `r = sort_matrix([[6, 17, -5], …])`.



_TRI = r"\b(sort|sorts|sorted|sorting|order|ordered|arrange|rearrange)\b"
_CLES_DE_TRI = (("sum", r"\bsum\b", sum), ("len", r"\b(length|len|size)\b", len), ("max", r"\b(max|maximum|largest|greatest)\b", max),
                ("min", r"\b(min|minimum|smallest|lowest)\b", min), ("abs", r"\babsolute\b", abs),
                ("x[0]", r"\bfirst\b", lambda x: x[0]), ("x[1]", r"\bsecond\b", lambda x: x[1]), ("x[-1]", r"\blast\b", lambda x: x[-1]))


def _seq(v) -> bool:
    return isinstance(v, (list, tuple, str))


def _nombre(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _elements(args) -> list:
    """Les valeurs des arguments et, un niveau plus bas, les éléments des séquences et ensembles (`([3, 1], 2)` → 3, 1, 2)."""
    sortie = []
    for a in args:
        if isinstance(a, (list, tuple, set, frozenset)):
            sortie.extend(a)
        elif isinstance(a, dict):
            sortie.extend(a.values())
        else:
            sortie.append(a)
    return sortie


def _croit(xs, cle=lambda x: x, decroit=False) -> bool | None:
    try:
        ks = [cle(x) for x in xs]
        return all((a >= b) if decroit else (a <= b) for a, b in zip(ks, ks[1:]))
    except Exception:  # noqa: BLE001 — éléments non comparables : la propriété ne s'applique pas
        return None


def _permutation(args, s) -> bool | None:
    if not _seq(s):
        return None
    cands = [a for a in args if isinstance(a, (list, tuple, str, set, frozenset))]
    if not cands:
        return None
    cs = Counter(repr(_canon(x)) for x in s)
    return any(Counter(repr(_canon(x)) for x in a) == cs for a in cands)


def _sous_ensemble(args, s) -> bool | None:
    if not isinstance(s, (list, tuple, set, frozenset, str)):
        return None
    cands = [a for a in args if isinstance(a, (list, tuple, str, set, frozenset))]
    if not cands:
        return None
    vus = {repr(_canon(x)) for a in cands for x in a} | {repr(_canon(x)) for a in cands for y in a
                                                           if isinstance(y, (list, tuple, set)) for x in y}
    return all(repr(_canon(x)) in vus for x in s)


def _borne(args, s, plus_petit: bool) -> bool | None:
    if not _nombre(s):
        return None
    ns = [x for x in _elements(args) if _nombre(x)]
    if not ns:
        return None
    return all(s <= x + 1e-9 for x in ns) if plus_petit else all(s >= x - 1e-9 for x in ns)


def _appartient(args, s) -> bool | None:
    if isinstance(s, (list, dict, set)):
        return None
    els = _elements(args)
    if not els:
        return None
    k = repr(_canon(s))
    return any(repr(_canon(x)) == k for x in els)


def _proprietes_possibles(tache: dict) -> list[tuple[str, str, object]]:
    """Les propriétés annoncées par les mots de l'énoncé : [(nom, texte de l'assertion sur `r` = la sortie et `a` = les arguments,
    vérificateur(args, sortie) → True / False / None si elle ne s'applique pas)]. Exemple : MBPP 404 (« find minimum of two numbers ») →
    « minimum » (`r <= min(a)`), « appartient » (`r in a`)."""
    e = (tache.get("enonce") or "").lower()
    ps = []
    tri = _re.search(_TRI, e)
    dec = _re.search(r"\b(descending|decreasing|reverse|reversed)\b", e)
    if tri or _re.search(r"\b(reverse|rotate|shift|swap|move|shuffle)\b", e):
        ps.append(("permutation", "sorted(r) == sorted(a[0])", _permutation))
    if tri or _re.search(r"\b(ascending|increasing|descending|decreasing)\b", e):
        ps.append(("décroissant" if dec else "croissant", "list(r) == sorted(r" + (", reverse=True)" if dec else ")"),
                   lambda args, s, d=bool(dec): _croit(s, decroit=d) if _seq(s) else None))
        for nom, motif, f in _CLES_DE_TRI:
            if _re.search(motif, e):
                ps.append((f"{'décroissant' if dec else 'croissant'} selon {nom}",
                           f"all(k(x) {'>=' if dec else '<='} k(y) for x, y in zip(r, r[1:])), k = {nom}",
                           lambda args, s, f=f, d=bool(dec): _croit(s, f, d) if isinstance(s, (list, tuple)) and s else None))
    if _re.search(r"\b(unique|distinct|duplicates?|duplicate)\b", e):
        ps.append(("sans doublon", "len(set(r)) == len(r)",
                   lambda args, s: (len({repr(_canon(x)) for x in s}) == len(s)) if isinstance(s, (list, tuple, str)) else None))
    if _re.search(r"\b(extract|filter|remove|select|common|delete|elements?|get)\b", e):
        ps.append(("sous-ensemble", "all(x in a[0] for x in r)", _sous_ensemble))
    if _re.search(r"\b(min|minimum|smallest|lowest|least)\b", e):
        ps.append(("minimum", "r <= min(a)", lambda args, s: _borne(args, s, True)))
        ps.append(("appartient", "r in a", _appartient))
    if _re.search(r"\b(max|maximum|largest|biggest|greatest|highest)\b", e):
        ps.append(("maximum", "r >= max(a)", lambda args, s: _borne(args, s, False)))
        ps.append(("appartient", "r in a", _appartient))
    if _re.search(r"\b(count|counts|number of|how many|length)\b", e):
        ps.append(("compte", "isinstance(r, int) and r >= 0",
                   lambda args, s: (isinstance(s, int) and not isinstance(s, bool) and s >= 0) if _nombre(s) else None))
    if _re.search(r"\b(lower|lowercase|lower case)\b", e):
        ps.append(("minuscule", "r == r.lower()", lambda args, s: s == s.lower() if isinstance(s, str) else None))
    if _re.search(r"\b(upper|uppercase|upper case|capital)\b", e):
        ps.append(("majuscule", "r == r.upper()", lambda args, s: s == s.upper() if isinstance(s, str) else None))
    vus, sortie = set(), []
    for p in ps:
        if p[0] not in vus:
            vus.add(p[0])
            sortie.append(p)
    return sortie


def _args_de_l_appel(appel: str) -> tuple | None:
    """`sort_matrix([[1, 2], [3]])` → `([[1, 2], [3]],)` ; None si un argument n'est pas un littéral."""
    try:
        n = ast.parse(appel, mode="eval").body
        return tuple(ast.literal_eval(a) for a in n.args)
    except Exception:  # noqa: BLE001
        return None


def batterie(tache: dict) -> list[tuple[str, str, object]]:
    """À quoi ça sert : les assertions propres du système pour une tâche — les propriétés annoncées par l'énoncé que les 3 couples
    visibles confirment. Exemple : MBPP 12 → [« permutation », « croissant selon sum »] (« croissant » est retirée : le 3ᵉ test la
    contredit) ; MBPP 341 (« convert the given set into ordered tuples ») → [« croissant »] ; MBPP 404 → [« minimum », « appartient »].
    Ce qu'elle fait : `_proprietes_possibles`, puis garde celles qui s'appliquent à au moins 2 couples visibles et qu'aucun ne contredit."""
    from code_sachable.recherche_valeurs import lire_but
    try:
        but = lire_but(tache)
    except Exception:  # noqa: BLE001
        return []
    couples = []
    for ent, att in zip(but["entrees"], but["attendus"]):
        if att is None:
            continue
        try:
            couples.append((ast.literal_eval(ent), ast.literal_eval(att)))
        except Exception:  # noqa: BLE001
            continue
    gardees = []
    for nom, texte, f in _proprietes_possibles(tache):
        verdicts = []
        for args, s in couples:
            try:
                verdicts.append(f(args, s))
            except Exception:  # noqa: BLE001
                verdicts.append(None)
        appliquee = [v for v in verdicts if v is not None]
        if len(appliquee) >= 2 and all(appliquee):
            gardees.append((nom, texte, f))
    return gardees


def assertions_de_la_batterie(tache: dict, appels: list[str], n: int = 3) -> list[str]:
    """La batterie écrite en assertions Python sur les `n` premières entrées tirées (pour la lecture). Exemple (MBPP 404) :
    `r = minimum(7, -3); a = (7, -3); assert r <= min(a)`."""
    sortie = []
    for nom, texte, _ in batterie(tache):
        for appel in appels[:n]:
            args = _args_de_l_appel(appel)
            if args is not None:
                sortie.append(f"r = {appel}; a = {args!r}; assert {texte}    # {nom}")
    return sortie


def violations(tache: dict, comp: dict, props: list | None = None) -> list[int]:
    """Par vert, le nombre de (propriété, entrée tirée) où sa sortie contredit la batterie. Exemple : MBPP 404, `return a` sur
    `minimum(7, -3)` rend 7 > −3 : une violation de « minimum » et aucune de « appartient »."""
    from code_sachable.juge_strict import _relire
    props = batterie(tache) if props is None else props
    if not props:
        return [0] * len(comp["cles"])
    args = [_args_de_l_appel(a) for a in comp["appels"]]
    sortie = []
    for vals in comp.get("valeurs") or [[None] * len(args)] * len(comp["cles"]):
        n = 0
        for a, x in zip(args, vals):
            if a is None or x is None:
                continue
            s = _relire(x)
            for _, _, f in props:
                try:
                    v = f(a, s)
                except Exception:  # noqa: BLE001
                    v = None
                n += v is False
        sortie.append(n)
    return sortie


# ═══════════════════════════════ 3. le choix ═══════════════════════════════

def noeuds(programme: str) -> int:
    """Le nombre de nœuds de l'arbre du programme (la simplicité) ; `def f(x): return x` → 7."""
    try:
        return sum(1 for _ in ast.walk(ast.parse(programme)))
    except SyntaxError:
        return 10 ** 6


def type_attendu_respecte(tache: dict, sortes: list[str], seuil: float = 0.9) -> bool:
    """Vrai quand au moins 90 % des valeurs rendues sur les entrées tirées ont une sorte que les assertions visibles attendent. Exemple :
    MBPP 20 (les tests attendent `True` / `False`) : `return x // 383` rend des « nombre » → faux. Sans sorte attendue lue : vrai.
    Un nombre est accepté là où un booléen est attendu seulement s'il vaut 0 ou 1 — ce test-là est fait par la sorte « bool » seule ici."""
    from code_sachable.critique import sortes_attendues
    att = sortes_attendues(tache)
    if not att:
        return True
    valeurs = [s for s in sortes if s not in ("!", "?")]
    if not valeurs:
        return False
    return sum(1 for s in valeurs if att.get(s)) / len(valeurs) >= seuil


def recopie_un_litteral(tache: dict, programme: str) -> bool:
    """Vrai quand le programme contient un littéral pris dans les tests visibles et absent de l'énoncé (hors 0, 1, 2, −1, « », « ␣ »).
    Exemple : MBPP 20, `return x // 383` (383 est dans `is_woodall(383) == True`) → vrai. S'appuie sur `critique.traits_statiques`."""
    from code_sachable.critique import traits_statiques
    return traits_statiques(tache, programme)["magiques"] > 0


def forme_reduite(programme: str) -> str:
    """À quoi ça sert : compter une seule fois les variantes d'écriture qu'une recherche meilleur d'abord produit d'un même programme.
    Exemple (MBPP 12) : `v1 = sorted(M, key=sum)` / `return v1`, `M = sorted(M, key=sum)` / `return M`, `return sorted(M, key=sum)` /
    `return sorted(M, key=M)` (code mort) → tous `return sorted(M, key=sum)`.
    Ce qu'elle fait, au niveau du corps, jusqu'à ce que rien ne change : coupe ce qui suit le premier `return` ; retire une affectation
    `nom = E` dont le nom n'est plus lu ensuite (gardée comme expression `E` si E contient un appel, qui peut avoir un effet) ; remplace
    `nom = E` suivi de `return nom` par `return E`. Rend le texte du corps réduit (`ast.unparse`), ou le programme si l'analyse échoue."""
    try:
        arbre = ast.parse(programme)
    except SyntaxError:
        return programme
    f = next((n for n in arbre.body if isinstance(n, ast.FunctionDef)), None)
    if f is None:
        return programme
    corps = list(f.body)
    for i, st in enumerate(corps):
        if isinstance(st, ast.Return):
            corps = corps[:i + 1]
            break

    def lus(sts) -> set:
        return {n.id for st in sts for n in ast.walk(st) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}

    change = True
    while change:
        change = False
        for i, st in enumerate(corps):
            if isinstance(st, ast.Assign) and len(st.targets) == 1 and isinstance(st.targets[0], ast.Name):
                nom = st.targets[0].id
                suite = corps[i + 1:]
                if (len(suite) == 1 and isinstance(suite[0], ast.Return) and isinstance(suite[0].value, ast.Name)
                        and suite[0].value.id == nom):
                    corps[i:] = [ast.Return(value=st.value)]
                    change = True
                    break
                if nom not in lus(suite):
                    a_un_appel = any(isinstance(n, ast.Call) for n in ast.walk(st.value))
                    corps[i:i + 1] = [ast.Expr(value=st.value)] if a_un_appel else []
                    change = True
                    break
    if not corps:
        corps = [ast.Pass()]
    try:
        return "\n".join(ast.unparse(ast.fix_missing_locations(st)) for st in corps)
    except Exception:  # noqa: BLE001 — un arbre qu'on ne sait pas réécrire : le programme tel quel
        return programme


def _mots_de_l_enonce(tache: dict) -> set:
    import re
    return {m for m in re.findall(r"[a-z]+", (tache.get("enonce") or "").lower()) if len(m) >= 3}


def noms_de_l_enonce(tache: dict, programme: str) -> int:
    """À quoi ça sert : le « relecteur » — combien des opérations du programme l'énoncé nomme.
    Exemple (MBPP 12, « sort a given matrix … according to the sum of its rows ») : `sorted(M, key=sum)` → 2 (`sorted` ~ « sort »,
    `sum` = « sum ») ; `sorted(M, key=sorted)` → 1. MBPP 404 (« find minimum of two numbers ») : `min(a, b)` → 1, `a + 0` → 0.
    Ce qu'elle fait : les noms lus (hors paramètres, variables `v1`…, nom de la fonction) et les attributs ; un nom d'au moins 3 lettres
    compte quand un mot de l'énoncé d'au moins 3 lettres en est un préfixe ou l'inverse (`min` / « minimum », `sorted` / « sort ») ;
    rend le nombre de noms distincts qui comptent."""
    try:
        arbre = ast.parse(programme)
    except SyntaxError:
        return 0
    params = {p.lstrip("*") for p in tache.get("parametres") or []}
    noms = set()
    for n in ast.walk(arbre):
        if isinstance(n, ast.Name) and n.id not in params and n.id != tache.get("entree") and not (
                n.id.startswith("v") and n.id[1:].isdigit()):
            noms.add(n.id.lower())
        elif isinstance(n, ast.Attribute):
            noms.add(n.attr.lower())
    mots = _mots_de_l_enonce(tache)
    return sum(1 for nm in noms if len(nm) >= 3 and any(m.startswith(nm) or nm.startswith(m) for m in mots))


REGLES = ("premier", "accord", "accord_logp2", "accord_logp8", "accord_type", "accord_magiques", "accord_filtres",
          "accord_filtres_logp8", "accord_critique", "accord_moyen", "accord_proches", "accord_formes", "accord_formes_filtres",
          "relecteur", "accord_formes_relecteur", "relecteur_accord_formes", "batterie", "batterie_premier",
          "batterie_accord", "batterie_relecteur_accord_formes")


def _sigmoide(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-max(-50.0, min(50.0, x))))


class Choix:
    """Les verts d'une tâche, leur comportement, et le choix par chaque règle à un budget donné.

    `verts` : [{"essayes": rang du programme dans la recherche, "programme", "logp"}…] dans l'ordre où la recherche les a trouvés ;
    `comp` : la sortie de `comportements` pour ces verts (même ordre)."""

    def __init__(self, tache: dict, verts: list[dict], comp: dict, critique=None):
        self.tache = tache
        self.verts = verts
        self.comp = comp
        self.critique = critique
        self.noeuds = [noeuds(v["programme"]) for v in verts]
        self.type_ok = [type_attendu_respecte(tache, s) for s in comp["sortes"]]
        self.magique = [recopie_un_litteral(tache, v["programme"]) for v in verts]
        self.cle = [tuple(c) for c in comp["cles"]]
        self.forme = [forme_reduite(v["programme"]) for v in verts]
        self.enonce = [noms_de_l_enonce(tache, v["programme"]) for v in verts]
        self.batterie = batterie(tache)
        self.violations = violations(tache, comp, self.batterie)
        proches = [i for i, n in enumerate(comp["niveaux"]) if n in ("test", "voisin", "proche")]
        self.cle_proche = [tuple(c[i] for i in proches) for c in comp["cles"]]

    def dans_budget(self, budget: int) -> list[int]:
        return [k for k, v in enumerate(self.verts) if v["essayes"] <= budget]

    def _probas_critique(self, ind: list[int]) -> list[float]:
        """La probabilité d'être juste donnée par le critique de C4c (`critique.json`, appris sur MBPP train), ses traits calculés sur NOS
        entrées (sans la référence, sans les assertions cachées)."""
        from code_sachable.critique import traits
        emp = [list(self.comp["cles"][k]) for k in range(len(self.verts))]
        M = traits(self.tache, self.verts, self.comp["niveaux"], emp, self.comp["sortes"], ind)
        return [_sigmoide(s) for s in self.critique.score(M)]

    def groupes(self, ind: list[int], par_proches: bool = False) -> dict[tuple, list[int]]:
        g: dict[tuple, list[int]] = defaultdict(list)
        cles = self.cle_proche if par_proches else self.cle
        for k in ind:
            g[cles[k]].append(k)
        return g

    def choisir(self, regle: str, budget: int) -> int | None:
        """À quoi ça sert : l'indice du vert rendu par la règle `regle` parmi les verts trouvés dans les `budget` premiers programmes.
        Exemple : MBPP 404 (« le minimum de deux nombres »), 24 verts, règle « accord » : la classe « rendre a » (14 verts) l'emporte sur
        celle de `min(a, b)` (10) ; règle « premier » : `return a + 0`.
        Ce qu'elle fait : « premier » = le premier trouvé ; « accord* » = le groupe de plus grand poids (somme des poids de ses verts ;
        à égalité, celui qui contient le vert trouvé le plus tôt), puis son vert le plus simple. Poids : 1 (« accord »), exp((logp −
        logp max) / τ) (« accord_logpτ »), probabilité du critique (« accord_critique »). Filtres avant le groupement : sorte attendue
        (« _type »), pas de littéral recopié (« _magiques »), les deux (« _filtres ») ; si un filtre retire tous les verts, il est ignoré.
        « accord_moyen » : le vert dont la somme des accords (part des entrées où il rend la même chose qu'un autre vert) est la plus grande,
        sans groupement exact. « accord_proches » : groupes formés sur les entrées des tests, voisines et proches seulement."""
        ind = self.dans_budget(budget)
        if not ind:
            return None
        if regle == "premier":
            return ind[0]
        if regle.startswith("batterie"):
            # la batterie d'abord : seuls restent les verts qui la contredisent le moins (puis le type attendu) ; le reste du choix est
            # celui de la règle nommée après « batterie_ » (par défaut « accord_formes_relecteur »)
            m = min(self.violations[k] for k in ind)
            ind = [k for k in ind if self.violations[k] == m]
            f = [k for k in ind if self.type_ok[k]]
            ind = f or ind
            suite = regle[len("batterie_"):] if regle.startswith("batterie_") else "accord_formes_relecteur"
            return self._choisir_parmi(suite, ind)
        return self._choisir_parmi(regle, ind)

    def _choisir_parmi(self, regle: str, ind: list[int]) -> int:
        if regle == "premier":
            return ind[0]
        if regle in ("accord_type", "accord_filtres", "accord_filtres_logp8", "accord_formes_filtres"):
            f = [k for k in ind if self.type_ok[k]]
            ind = f or ind
        if regle in ("accord_magiques", "accord_filtres", "accord_filtres_logp8", "accord_formes_filtres"):
            f = [k for k in ind if not self.magique[k]]
            ind = f or ind
        if regle == "accord_moyen":
            n_e = len(self.cle[ind[0]]) or 1
            score = {k: sum(sum(1 for a, b in zip(self.cle[k], self.cle[j]) if a == b) / n_e for j in ind if j != k) for k in ind}
            meilleur = max(score.values())
            candidats = [k for k in ind if score[k] >= meilleur - 1e-9]
            return min(candidats, key=lambda k: (self.noeuds[k], self.verts[k]["essayes"]))
        if regle in ("accord_logp2", "accord_logp8", "accord_filtres_logp8"):
            tau = 2.0 if regle == "accord_logp2" else 8.0
            m = max(self.verts[k].get("logp", 0.0) for k in ind)
            poids = {k: math.exp((self.verts[k].get("logp", 0.0) - m) / tau) for k in ind}
        elif regle == "accord_critique" and self.critique is not None:
            poids = dict(zip(ind, self._probas_critique(ind)))
        else:
            poids = {k: 1.0 for k in ind}
        g = self.groupes(ind, par_proches=regle == "accord_proches")

        def formes(ks):
            return len({self.forme[k] for k in ks})

        def relu(ks):
            return max(self.enonce[k] for k in ks)

        def tot(ks):
            return -min(self.verts[k]["essayes"] for k in ks)

        if regle in ("accord_formes", "accord_formes_filtres"):
            cle = lambda ks: (formes(ks), tot(ks))  # noqa: E731
        elif regle == "relecteur":
            cle = lambda ks: (relu(ks), tot(ks))  # noqa: E731
        elif regle == "accord_formes_relecteur":
            cle = lambda ks: (formes(ks), relu(ks), tot(ks))  # noqa: E731
        elif regle == "relecteur_accord_formes":
            cle = lambda ks: (relu(ks), formes(ks), tot(ks))  # noqa: E731
        else:
            cle = lambda ks: (sum(poids[k] for k in ks), tot(ks))  # noqa: E731
        meilleur = max(g.values(), key=cle)
        if regle in ("relecteur", "relecteur_accord_formes"):
            return min(meilleur, key=lambda k: (-self.enonce[k], self.noeuds[k], self.verts[k]["essayes"]))
        return min(meilleur, key=lambda k: (self.noeuds[k], self.verts[k]["essayes"]))


REGLE_PAR_DEFAUT = "batterie"


def choisir_vert(tache: dict, verts: list, bac, regle: str = REGLE_PAR_DEFAUT, budget: int | None = None) -> dict | None:
    """L'INTERFACE (pour l'assemblage) : parmi les verts d'une tâche, celui à rendre, choisi sans la référence.

    Entrées : `tache` = la tâche du protocole A (`recherche.tache_du_protocole` : clés `id`, `entree`, `parametres`, `enonce`, `tests`,
    `setup`) ; `verts` = les programmes verts dans l'ordre où la recherche les a trouvés, chacun une chaîne (le texte complet
    `def f(...): ...`) ou un dict {"programme", "essayes" (rang dans la recherche, facultatif), "logp" (facultatif)} ; `bac` = un
    `bac.Bac` ouvert (les verts y sont exécutés sur ~110 entrées tirées sans la référence, 0,5 s par appel) ; `regle` ∈ `REGLES` ;
    `budget` : seuls les verts de rang ≤ budget comptent (None : tous).
    Sortie : None s'il n'y a aucun vert ; sinon {"indice" (dans `verts`), "programme", "regle", "groupe" (indices des verts de même
    comportement), "groupes" (nombre de comportements distincts), "formes" (variantes distinctes dans le groupe choisi),
    "relecteur" (noms de l'énoncé dans le programme), "type_ok", "magique", "violations" (du vert choisi), "violations_min_max",
    "batterie" (noms des propriétés gardées)}.
    Exemple : MBPP 404, 24 verts (`return a + 0` premier, `return min(a, b)` au 324ᵉ programme) → règle par défaut : `return min(a, b)`
    (la batterie garde « minimum » et « appartient » ; `return a` rend 7 sur `minimum(7, -3)`, une violation de « minimum »)."""
    vs = [v if isinstance(v, dict) else {"programme": v} for v in verts]
    vs = [dict(v, essayes=v.get("essayes", i + 1), logp=v.get("logp", 0.0)) for i, v in enumerate(vs)]
    if not vs:
        return None
    comp = comportements(tache, [v["programme"] for v in vs], bac)
    ch = Choix(tache, vs, comp, _charger_critique() if regle == "accord_critique" else None)
    b = budget if budget is not None else max(v["essayes"] for v in vs)
    i = ch.choisir(regle, b)
    if i is None:
        return None
    groupe = [k for k in ch.dans_budget(b) if ch.cle[k] == ch.cle[i]]
    return {"indice": i, "programme": vs[i]["programme"], "regle": regle, "groupe": groupe,
            "groupes": len(ch.groupes(ch.dans_budget(b))), "formes": len({ch.forme[k] for k in groupe}),
            "relecteur": ch.enonce[i], "type_ok": ch.type_ok[i], "magique": ch.magique[i],
            "violations": ch.violations[i], "violations_min_max": (min(ch.violations), max(ch.violations)),
            "batterie": [nom for nom, _, _ in ch.batterie]}


# ═══════════════════════════════ 4. la collecte des verts (recherche d'I2 et solveur de l'énoncé) ═══════════════════════════════

class BacQuiContinue:
    """À quoi ça sert : faire continuer la recherche d'I2 après son premier vert sans modifier son code.
    Exemple : MBPP 404, la recherche d'I2 rendrait `return a + 0` (1er vert) ; derrière ce bac elle va jusqu'au 1 000ᵉ programme et
    `verts` contient aussi `return min(a, b)`.
    Ce qu'elle fait : `tester` exécute les tests sans arrêt au premier vert ; chaque programme reçoit un rang (1, 2, 3… dans l'ordre où la
    recherche les envoie, qui est l'ordre de son compteur `essayes`) ; un vert est relevé (rang, programme, log-score lu dans la variable
    `lot` de la boucle appelante quand elle existe) puis rendu « rouge » à la recherche. Tout le reste est délégué au vrai bac."""

    def __init__(self, bac):
        self._bac = bac
        self.rang = 0
        self.verts: list[dict] = []

    def __getattr__(self, nom):
        return getattr(self._bac, nom)

    def tester(self, programmes, tests, setup="", arret_au_premier_vert=False):
        res = self._bac.tester(programmes, tests, setup, arret_au_premier_vert=False)
        lot = sys._getframe(1).f_locals.get("lot")
        etats = {}
        if isinstance(lot, list) and len(lot) == len(programmes):
            etats = {i: x[1] for i, x in enumerate(lot) if isinstance(x, tuple) and len(x) == 2}
        sortie = []
        for i, (p, (etat, typ)) in enumerate(zip(programmes, res)):
            self.rang += 1
            if etat == "vert":
                e = etats.get(i)
                self.verts.append({"essayes": self.rang, "programme": p,
                                   "logp": round(e.logp, 3) if e is not None and hasattr(e, "logp") else 0.0,
                                   "instructions": getattr(e, "instructions", None)})
                sortie.append(("rouge", "vert caché (I6)"))
            else:
                sortie.append((etat, typ))
        return sortie


def _borner_memoire() -> None:
    import resource
    try:
        resource.setrlimit(resource.RLIMIT_DATA, (6 << 30, 6 << 30))
    except (ValueError, OSError):
        pass


def _taches(jeu: str, cote: str) -> list[dict]:
    from code_sachable.recherche import _taches as taches_c4b
    return taches_c4b(jeu, cote, None)


def _ouvrier_collecte(rang: int, ouvriers: int, a: dict, chemin: str) -> None:
    _borner_memoire()
    from code_sachable.bac import Bac
    from code_sachable.enonce import solveur_enonce, tuteurs_enonce
    taches = _taches(a["jeu"], a["cote"])
    if a.get("seulement_verts_de"):
        # la recherche est déterministe jusqu'à son premier vert : une tâche sans vert dans le même budget n'en a pas ici non plus
        garder = {r["id"] for r in (json.loads(l) for l in open(a["seulement_verts_de"], encoding="utf-8"))
                  if r.get("resolu") and r.get("essayes", 10 ** 9) <= a["budget"]}
        taches = [t for t in taches if t["id"] in garder]
    if a.get("ids"):
        taches = [t for t in taches if t["id"] in set(a["ids"])]
    T = tuteurs_enonce()
    if a["source"] == "valeurs":
        from code_sachable.recherche_valeurs import solveur_valeurs
        moteur = solveur_valeurs(T, a["budget"], a["temps"])
    else:
        moteur = solveur_enonce(T, "tuteurs", a["budget"], a["temps"])
        moteur.verts_max = 10 ** 9
    with Bac(delai=0.5) as bac, open(chemin, "w", encoding="utf-8") as f:
        for k, t in enumerate(taches):
            if k % ouvriers != rang:
                continue
            t0 = time.perf_counter()
            try:
                if a["source"] == "valeurs":
                    b = BacQuiContinue(bac)
                    r = moteur.resoudre(t, b, t["tests"])
                    verts = [v for v in b.verts if v["essayes"] <= a["budget"]]
                else:
                    r = moteur.resoudre(t, bac, t["tests"])
                    verts = r.get("verts") or []
                ligne = {"id": t["id"], "source": a["source"], "budget": a["budget"], "fin": r.get("fin"),
                         "essayes_total": r.get("essayes_total", r.get("essayes")), "secondes": round(time.perf_counter() - t0, 2),
                         "resolu": bool(verts), "essayes": verts[0]["essayes"] if verts else None, "verts": verts}
            except Exception as x:  # noqa: BLE001 — une erreur sur une tâche n'arrête pas l'ouvrier
                ligne = {"id": t["id"], "source": a["source"], "erreur": f"{type(x).__name__}: {x}"[:300], "verts": []}
            f.write(json.dumps(ligne, ensure_ascii=False) + "\n")
            f.flush()


def collecter(a: dict) -> Path:
    import multiprocessing as mp
    DONNEES.mkdir(parents=True, exist_ok=True)
    nom = a["sortie"] or f"verts-{a['source']}-{a['jeu']}-{a['cote']}-b{a['budget']}"
    ctx = mp.get_context("spawn")
    chemins = [str(DONNEES / f"{nom}.part{r}.jsonl") for r in range(a["ouvriers"])]
    procs = [ctx.Process(target=_ouvrier_collecte, args=(r, a["ouvriers"], a, c)) for r, c in enumerate(chemins)]
    t0 = time.perf_counter()
    for p in procs:
        p.start()
    for p in procs:
        p.join()
    lignes = sorted((json.loads(l) for c in chemins for l in open(c, encoding="utf-8")), key=lambda x: x["id"])
    sortie = DONNEES / f"{nom}.jsonl"
    with sortie.open("w", encoding="utf-8") as f:
        for x in lignes:
            f.write(json.dumps(x, ensure_ascii=False) + "\n")
    for c in chemins:
        Path(c).unlink()
    print(json.dumps({"fichier": str(sortie), "tâches": len(lignes), "avec un vert": sum(1 for x in lignes if x.get("verts")),
                      "verts": sum(len(x.get("verts") or []) for x in lignes), "secondes": round(time.perf_counter() - t0)},
                     ensure_ascii=False), flush=True)
    return sortie


# ═══════════════════════════════ 5. la mesure (juge strict, à budget égal) ═══════════════════════════════

def _charger_critique():
    from code_sachable.critique import Critique
    import numpy as np
    chemin = RACINE_POC / "data" / "connaissance" / "c4c" / "critique.json"
    if not chemin.exists():
        return None
    d = json.loads(chemin.read_text(encoding="utf-8"))
    c = Critique(d.get("l2", 1e-2))
    c.w, c.mu, c.sd = np.array(d["w"]), np.array(d["mu"]), np.array(d["sd"])
    return c


def _ouvrier_mesure(rang: int, ouvriers: int, a: dict, chemin: str) -> None:
    """Pour chaque tâche du fichier de verts : comportements, choix de chaque règle à chaque budget, verdict du juge strict de chaque vert
    choisi et des représentants des groupes (plafond), ancien juge des verts choisis."""
    _borner_memoire()
    from code_sachable.bac import Bac
    from code_sachable.entrainer import juger_reponse
    from code_sachable.juge_strict import _taches_du_jeu, juger_strict, lire_oracle
    taches = {t["id"]: t for t in _taches_du_jeu(a["jeu"])}
    oracle = lire_oracle(a["jeu"])
    critique = _charger_critique()
    lignes = [json.loads(l) for l in open(a["verts"], encoding="utf-8")]
    lignes = [x for x in lignes if x.get("verts")]
    with Bac(delai=1.0) as bac, open(chemin, "w", encoding="utf-8") as f:
        for k, x in enumerate(lignes):
            if k % ouvriers != rang or x["id"] not in taches:
                continue
            t0 = time.perf_counter()
            t = taches[x["id"]]
            verts = x["verts"]
            comp = comportements(t, [v["programme"] for v in verts], bac)
            ch = Choix(t, verts, comp, critique)
            choisis = {r: {b: ch.choisir(r, b) for b in a["budgets"]} for r in REGLES}
            # ce qu'il faut juger : les choisis, puis, pour le plafond, tous les verts (ou, au-delà de JUGES_MAX_PAR_TACHE, le premier
            # et le plus simple de chaque groupe)
            a_juger = {i for d in choisis.values() for i in d.values() if i is not None}
            if len(verts) <= JUGES_MAX_PAR_TACHE:
                a_juger |= set(range(len(verts)))
                plafond_exact = True
            else:
                for ks in ch.groupes(list(range(len(verts)))).values():
                    a_juger.add(ks[0])
                    a_juger.add(min(ks, key=lambda j: (ch.noeuds[j], verts[j]["essayes"])))
                plafond_exact = False
            strict = {}
            for i in sorted(a_juger):
                if "juste_strict" in verts[i]:
                    strict[i] = bool(verts[i]["juste_strict"])          # déjà étiqueté (fichiers de C4c)
                elif x["id"] in oracle:
                    strict[i] = bool(juger_strict(t, verts[i]["programme"], bac, oracle[x["id"]])["juste_strict"])
            groupe_de = {}
            for gi, ks in enumerate(ch.groupes(list(range(len(verts)))).values()):
                for j in ks:
                    groupe_de[j] = gi
            # le plafond par budget : au moins un vert juste dans le budget (un vert non jugé prend le verdict jugé de son groupe)
            juste_du_groupe = defaultdict(bool)
            for i, s in strict.items():
                juste_du_groupe[groupe_de[i]] |= s
            plafond = {b: any(strict.get(i, juste_du_groupe[groupe_de[i]]) for i in ch.dans_budget(b)) for b in a["budgets"]}
            ancien = {}
            for i in sorted({i for d in choisis.values() for i in d.values() if i is not None}):
                ancien[i] = bool(juger_reponse(t, verts[i]["programme"], bac)["juste"])
            f.write(json.dumps({
                "id": x["id"], "verts": len(verts), "groupes": len(set(groupe_de.values())), "entrees": len(comp["appels"]),
                "verts par budget": {b: len(ch.dans_budget(b)) for b in a["budgets"]},
                "choisis": choisis, "strict": {str(i): s for i, s in strict.items()}, "ancien": {str(i): s for i, s in ancien.items()},
                "plafond": plafond, "plafond_exact": plafond_exact, "groupe": [groupe_de[i] for i in range(len(verts))],
                "noeuds": ch.noeuds, "formes": ch.forme, "relecteur": ch.enonce, "violations": ch.violations,
                "batterie": [nom for nom, _, _ in ch.batterie], "type_ok": ch.type_ok, "magique": ch.magique,
                "programmes": [v["programme"] for v in verts], "essayes": [v["essayes"] for v in verts],
                "logp": [v.get("logp", 0.0) for v in verts], "secondes": round(time.perf_counter() - t0, 2)}, ensure_ascii=False) + "\n")
            f.flush()


def bilan(lignes: list[dict], budgets) -> dict:
    """Par règle et par budget : tâches à vert, justes au juge strict, justes à l'ancien juge, plafond (au moins un vert juste), et les
    tâches gagnées / perdues par rapport au premier vert."""
    sortie = {}
    for b in budgets:
        bs = str(b)
        d = {"tâches avec un vert": sum(1 for x in lignes if x["verts par budget"][bs] > 0),
             "plafond": sum(1 for x in lignes if x["plafond"][bs])}
        premiers = {x["id"] for x in lignes if x["choisis"]["premier"][bs] is not None
                    and x["strict"].get(str(x["choisis"]["premier"][bs]))}
        for r in REGLES:
            js, ja = set(), 0
            for x in lignes:
                i = x["choisis"][r][bs]
                if i is None:
                    continue
                if x["strict"].get(str(i)):
                    js.add(x["id"])
                ja += bool(x["ancien"].get(str(i)))
            d[r] = {"juste strict": len(js), "juste ancien": ja, "gagnées": sorted(js - premiers), "perdues": sorted(premiers - js)}
        sortie[bs] = d
    return sortie


def mesurer(a: dict) -> dict:
    import multiprocessing as mp
    DONNEES.mkdir(parents=True, exist_ok=True)
    nom = a["nom"]
    ctx = mp.get_context("spawn")
    chemins = [str(DONNEES / f"{nom}.part{r}.jsonl") for r in range(a["ouvriers"])]
    procs = [ctx.Process(target=_ouvrier_mesure, args=(r, a["ouvriers"], a, c)) for r, c in enumerate(chemins)]
    t0 = time.perf_counter()
    for p in procs:
        p.start()
    for p in procs:
        p.join()
    lignes = sorted((json.loads(l) for c in chemins for l in open(c, encoding="utf-8")), key=lambda x: x["id"])
    with (DONNEES / f"{nom}.jsonl").open("w", encoding="utf-8") as f:
        for x in lignes:
            f.write(json.dumps(x, ensure_ascii=False) + "\n")
    for c in chemins:
        Path(c).unlink()
    b = bilan(lignes, a["budgets"])
    b["fichier de verts"] = a["verts"]
    b["secondes au mur"] = round(time.perf_counter() - t0)
    (DONNEES / f"{nom}.bilan.json").write_text(json.dumps(b, ensure_ascii=False, indent=1), encoding="utf-8")
    afficher(b)
    return b


def afficher(b: dict) -> None:
    for bs, d in b.items():
        if not isinstance(d, dict) or "plafond" not in d:
            continue
        print(f"budget {bs} : {d['tâches avec un vert']} tâches à vert, plafond {d['plafond']}")
        for r in REGLES:
            x = d[r]
            print(f"  {r:22s} strict {x['juste strict']:3d}  ancien {x['juste ancien']:3d}  +{x['gagnées']} −{x['perdues']}")


def main() -> None:
    p = argparse.ArgumentParser()
    sous = p.add_subparsers(dest="commande", required=True)
    c = sous.add_parser("collecter")
    c.add_argument("--source", choices=("valeurs", "enonce"), required=True)
    c.add_argument("--jeu", default="mbpp-full")
    c.add_argument("--cote", default="test")
    c.add_argument("--budget", type=int, default=1000)
    c.add_argument("--temps", type=float, default=90.0)
    c.add_argument("--ouvriers", type=int, default=1)
    c.add_argument("--seulement-verts-de", default=None)
    c.add_argument("--ids", default=None)
    c.add_argument("--sortie", default=None)
    m = sous.add_parser("mesurer")
    m.add_argument("--verts", required=True)
    m.add_argument("--nom", required=True)
    m.add_argument("--jeu", default="mbpp-full")
    m.add_argument("--budgets", default="10,100,1000")
    m.add_argument("--ouvriers", type=int, default=1)
    a = vars(p.parse_args())
    if a["commande"] == "collecter":
        a["ids"] = a["ids"].split(",") if a["ids"] else None
        collecter(a)
    else:
        a["budgets"] = [int(x) for x in a["budgets"].split(",")]
        mesurer(a)


if __name__ == "__main__":
    main()
