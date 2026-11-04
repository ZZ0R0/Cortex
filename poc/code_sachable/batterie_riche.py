"""Lot 3 de PLAN-RAISONNEMENT, point 3 : une batterie de propriétés plus riche, les entrées COHÉRENTES avec l'énoncé, et le REFUS.

À quoi ça sert. Sur MBPP test (passe du lot 2), 234 tâches ont un vert rendu et 140 de ces verts sont faux au juge strict. Un vert faux
est un programme qui passe les assertions visibles et diffère de la référence ailleurs. Ce module donne au système deux moyens de le voir
sans la référence, et de répondre « pas de solution » plutôt qu'un faux.

Définitions, sur des cas réels.
- **Une propriété** (comme I6, `accord._proprietes_possibles`) : une promesse de l'énoncé vérifiable sur la sortie seule, pour toute
  entrée. MBPP 404 (« find minimum of two numbers ») : « minimum » (`r <= min(a)`). Ce module en ajoute, toujours annoncées par un mot
  de l'énoncé :
  « même longueur » (each / every / element-wise : `len(r) == len(a[i])`), « pairs » / « impairs » (even / odd : chaque élément de la
  liste rendue), « positifs » / « négatifs » (positive / negative : chaque élément ; un nombre rendu ≥ 0 pour « positive »), « inverse »
  (reverse : `r == a[i][::-1]`), « entre min et max » (average / mean / median : `min(a) <= r <= max(a)`), « indice » (index / position :
  `-1 <= r <= len(a[i])`), « sous-chaîne » (substring / prefix / suffix / extract, sortie chaîne : `r in a[i]`), « pas plus long »
  (remove / filter / delete / extract / select : `len(r) <= len(a[i])`), « sans espace » (remove … spaces : `' ' not in r`).
- **La batterie riche** (`batterie_riche`) : les propriétés annoncées que les assertions visibles confirment : elles s'appliquent à au
  moins min(2, nombre d'assertions) couples visibles et aucun ne les contredit. Avec un seul exemple (HumanEval), une seule
  confirmation suffit (la batterie d'I6 en demandait 2 et restait vide).
- **Une entrée cohérente avec l'énoncé** (`masque_coherent`) : une entrée tirée dont chaque argument a la sorte des arguments des
  assertions visibles (un entier là où les tests écrivent des entiers, une liste d'entiers là où ils écrivent des listes d'entiers), reste
  dans leur signe (≥ 0 si tous les tests sont ≥ 0, > 0 s'ils sont tous > 0), n'est pas vide si aucun test n'est vide, et reste dans leur
  ordre de grandeur (|v| ≤ 10 × le plus grand des tests + 10 ; longueur ≤ 3 × la plus longue + 5). MBPP train 827 (`sum_column(list1,
  C)`) : `sum_column([[1, 2], [3, 4]], -9)` n'est pas cohérente (les tests écrivent C ≥ 0) ; une exception sur elle ne compte pas.
- **L'invariance par permutation** (`entrees_permutees`, `violations_d_invariance`) : quand l'énoncé annonce un agrégat (sum, max,
  count, average, unique…) et rien qui dépende de l'ordre (index, first, sort, consecutive…), la sortie ne doit pas changer quand la
  liste en argument est retournée. Elle n'est PAS confirmable par les tests (ils ne donnent pas la sortie de la liste retournée) : c'est
  un trait pour le départage appris, jamais un refus.
- **Le refus** (`verdict_de_refus`) : le vert rendu est retiré (« pas de solution ») quand il contredit la batterie riche sur une entrée
  cohérente, ou, sur une tâche à un seul exemple visible, quand il écrit un littéral de cet exemple absent de l'énoncé
  (`REFUS_LITTERAL_UN_EXEMPLE`). Le refus par les exceptions sur les entrées cohérentes (`SEUIL_EXCEPTIONS`) existe mais est coupé : sur
  MBPP train il retire plus de gagnants justes que de faux (rapport du lot 3).

INTERFACE :
- `proprietes_riches(tache) -> list[(nom, texte, f)]` ; `batterie_riche(tache) -> list[(nom, texte, f)]`
- `masque_coherent(tache, appels) -> list[bool]`
- `violations_riches(tache, comp, props=None, masque=None) -> list[int]` (par programme ; seulement les entrées où `masque` est vrai)
- `exceptions_coherentes(comp, masque) -> list[float]` (par programme, part des entrées cohérentes où il lève)
- `entrees_permutees(tache, entrees, n=30) -> (appels supplémentaires, indices d'origine)` ; `annonce_un_agregat(tache) -> bool` ;
  `violations_d_invariance(cles_origine, cles_permutees, origine) -> int`
- `verdict_de_refus(tache, programme, bac, entrees=None) -> {"refus": bool, "raison": str, …}` : pour un vert de n'importe quelle source.
Option qui l'active : `systeme.py lancer --refus` (le refus) ; les traits entrent dans le concours par `concours.concourir(…,
traits_lot3=True)`.
"""

from __future__ import annotations

import ast
import re

# part des entrées cohérentes où le vert lève, au-delà de laquelle il est refusé. Réglé sur les gagnants de la règle du lot 2 (MBPP
# train, trois assertions et un exemple) : au-delà de 0,5, 4 gagnants justes et 1 faux ; le critère retire plus de justes que de faux,
# il est donc COUPÉ (1,01 : jamais atteint) ; un autre seuil reste appelable.
SEUIL_EXCEPTIONS = 1.01
REFUS_PAR_BATTERIE = True       # refuser un vert qui contredit la batterie riche sur une entrée cohérente (train : 3 justes, 34 faux)
# refuser, quand la tâche n'a qu'UN exemple visible, un vert qui écrit un littéral de cet exemple absent de l'énoncé (MBPP train à un
# exemple : 1 gagnant juste, 16 faux ; HumanEval 45 du lot 2 : `max(7.5, a - h)`)
REFUS_LITTERAL_UN_EXEMPLE = True

_AGREGAT = re.compile(r"\b(sum|total|max|maximum|min|minimum|largest|smallest|biggest|greatest|highest|lowest|average|mean|product|"
                      r"count|frequency|frequent|number of|unique|distinct|occurrences?)\b")
_ORDRE = re.compile(r"\b(index|indices|position|first|last|consecutive|adjacent|order|ordered|sort|sorted|subarray|subsequence|"
                    r"contiguous|reverse|rotate|pairs?|k-?th|n-?th|previous|next|before|after|left|right|prefix|suffix|alternate|"
                    r"increasing|decreasing|run|window|neighbou?rs?|zigzag|string)\b")


def _seqs(args) -> list:
    return [a for a in args if isinstance(a, (list, tuple, str))]


def _nombre(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _liste_nombres(s) -> bool:
    return isinstance(s, (list, tuple)) and bool(s) and all(_nombre(x) for x in s)


def _meme_longueur(args, s):
    if not isinstance(s, (list, tuple, str)):
        return None
    ls = [len(a) for a in args if isinstance(a, (list, tuple, str))]
    if not ls:
        return None
    return len(s) in ls


def _pairs(args, s, reste=0):
    if not isinstance(s, (list, tuple)) or not s or not all(isinstance(x, int) and not isinstance(x, bool) for x in s):
        return None
    return all(x % 2 == reste for x in s)


def _signe(args, s, positif=True):
    if _liste_nombres(s):
        return all((x > 0) if positif else (x < 0) for x in s)
    if _nombre(s) and positif:
        return s >= 0
    return None


def _inverse(args, s):
    if not isinstance(s, (list, tuple, str)):
        return None
    cands = [a for a in args if isinstance(a, type(s))]
    if not cands:
        return None
    return any(a[::-1] == s for a in cands)


def _entre_min_max(args, s):
    if not _nombre(s):
        return None
    from code_sachable.accord import _elements
    ns = [x for x in _elements(args) if _nombre(x)]
    if len(ns) < 2:
        return None
    return min(ns) - 1e-9 <= s <= max(ns) + 1e-9


def _indice(args, s):
    if not (isinstance(s, int) and not isinstance(s, bool)):
        return None
    ls = [len(a) for a in args if isinstance(a, (list, tuple, str))]
    if not ls:
        return None
    return -1 <= s <= max(ls)


def _sous_chaine(args, s):
    if not isinstance(s, str):
        return None
    cands = [a for a in args if isinstance(a, str)]
    if not cands:
        return None
    return any(s in a for a in cands)


def _pas_plus_long(args, s):
    if not isinstance(s, (list, tuple, str)):
        return None
    ls = [len(a) for a in args if isinstance(a, (list, tuple, str))]
    if not ls:
        return None
    return len(s) <= max(ls)


def _sans_espace(args, s):
    return (" " not in s) if isinstance(s, str) else None


def proprietes_riches(tache: dict) -> list[tuple[str, str, object]]:
    """Les propriétés d'I6 (`accord._proprietes_possibles`) et celles de ce module (voir l'en-tête), annoncées par les mots de l'énoncé.
    Exemple : MBPP train « Write a function to find the average of a list » → [« entre min et max »] (plus celles d'I6 que les mots
    annoncent)."""
    from code_sachable.accord import _proprietes_possibles
    e = (tache.get("enonce") or "").lower()
    ps = list(_proprietes_possibles(tache))
    if re.search(r"\b(each|every|element-?wise|corresponding|respective)\b", e):
        ps.append(("même longueur", "len(r) == len(a[i])", _meme_longueur))
    if re.search(r"\beven\b", e):
        ps.append(("pairs", "all(x % 2 == 0 for x in r)", lambda a, s: _pairs(a, s, 0)))
    if re.search(r"\bodd\b", e):
        ps.append(("impairs", "all(x % 2 == 1 for x in r)", lambda a, s: _pairs(a, s, 1)))
    if re.search(r"\bpositive\b", e):
        ps.append(("positifs", "all(x > 0 for x in r)", lambda a, s: _signe(a, s, True)))
    if re.search(r"\bnegative\b", e):
        ps.append(("négatifs", "all(x < 0 for x in r)", lambda a, s: _signe(a, s, False)))
    if re.search(r"\brevers", e):
        ps.append(("inverse", "r == a[i][::-1]", _inverse))
    if re.search(r"\b(average|mean|median|middle)\b", e):
        ps.append(("entre min et max", "min(a) <= r <= max(a)", _entre_min_max))
    if re.search(r"\b(index|position)\b", e):
        ps.append(("indice", "-1 <= r <= len(a[i])", _indice))
    if re.search(r"\b(substring|prefix|suffix|extract)\b", e):
        ps.append(("sous-chaîne", "r in a[i]", _sous_chaine))
    if re.search(r"\b(remove|filter|delete|extract|select|drop)\b", e):
        ps.append(("pas plus long", "len(r) <= len(a[i])", _pas_plus_long))
    if re.search(r"\b(remove|without|strip|delete)\b.*\b(spaces?|whitespaces?)\b", e):
        ps.append(("sans espace", "' ' not in r", _sans_espace))
    vus, sortie = set(), []
    for p in ps:
        if p[0] not in vus:
            vus.add(p[0])
            sortie.append(p)
    return sortie


def couples_visibles(tache: dict) -> list[tuple[tuple, object]]:
    """Les couples (arguments, sortie attendue) des assertions visibles, en valeurs Python."""
    from code_sachable.recherche_valeurs import lire_but
    try:
        but = lire_but(tache)
    except Exception:  # noqa: BLE001
        return []
    out = []
    for ent, att in zip(but["entrees"], but["attendus"]):
        if att is None:
            continue
        try:
            a = ast.literal_eval(ent)
            out.append((a if isinstance(a, tuple) else (a,), ast.literal_eval(att)))
        except Exception:  # noqa: BLE001
            continue
    return out


def batterie_riche(tache: dict) -> list[tuple[str, str, object]]:
    """Les propriétés riches confirmées par les assertions visibles (au moins min(2, nombre de couples) applications, aucune
    contradiction). Exemple : HumanEval 45 imité (un exemple, « area for a triangle ») → [] ; MBPP 404 → [« minimum », « appartient »]."""
    couples = couples_visibles(tache)
    if not couples:
        return []
    besoin = min(2, len(couples))
    gardees = []
    for nom, texte, f in proprietes_riches(tache):
        verdicts = []
        for args, s in couples:
            try:
                verdicts.append(f(args, s))
            except Exception:  # noqa: BLE001
                verdicts.append(None)
        app = [v for v in verdicts if v is not None]
        if len(app) >= besoin and all(app):
            gardees.append((nom, texte, f))
    return gardees


# ═══════════════════════════════ les entrées cohérentes ═══════════════════════════════

def _sorte(v) -> str:
    if isinstance(v, bool):
        return "bool"
    if isinstance(v, int):
        return "int"
    if isinstance(v, float):
        return "float"
    return type(v).__name__


def _sortes_elements(v) -> set:
    if isinstance(v, (list, tuple, set, frozenset)):
        return {_sorte(x) for x in v}
    if isinstance(v, dict):
        return {_sorte(x) for x in v.values()}
    return set()


def domaine(tache: dict) -> list[dict] | None:
    """Par position d'argument, ce que les assertions visibles en montrent : sortes, signe, vide ou non, grandeur, sortes des éléments.
    None sans couple lisible. Exemple : MBPP 17 (`square_perimeter(10)`, `(5)`, `(4)`) → [{sortes: {int}, min: 4, max_abs: 10,
    positif: True}]."""
    couples = couples_visibles(tache)
    if not couples:
        return None
    n = min(len(a) for a, _ in couples)
    out = []
    for i in range(n):
        vs = [a[i] for a, _ in couples]
        d = {"sortes": {_sorte(v) for v in vs}}
        ns = [v for v in vs if _nombre(v)]
        if ns and len(ns) == len(vs):
            d["min"] = min(ns)
            d["max_abs"] = max(abs(v) for v in ns)
        sq = [v for v in vs if isinstance(v, (list, tuple, str, dict, set))]
        if sq and len(sq) == len(vs):
            d["non_vide"] = all(len(v) > 0 for v in sq)
            d["long_max"] = max(len(v) for v in sq)
            el = set().union(*(_sortes_elements(v) for v in sq))
            if el:
                d["elements"] = el
                ens = [x for v in sq if isinstance(v, (list, tuple, set)) for x in v if _nombre(x)]
                if ens:
                    d["el_min"] = min(ens)
                    d["el_max_abs"] = max(abs(x) for x in ens)
        out.append(d)
    return out


def _coherent(args: tuple, dom: list[dict]) -> bool:
    if len(args) != len(dom):
        return False
    for v, d in zip(args, dom):
        s = _sorte(v)
        if s not in d["sortes"] and not (s == "int" and "float" in d["sortes"]):
            return False
        if "min" in d and _nombre(v):
            if d["min"] > 0 and v <= 0 or d["min"] >= 0 and v < 0:
                return False
            if abs(v) > 10 * d["max_abs"] + 10:
                return False
        if "long_max" in d and isinstance(v, (list, tuple, str, dict, set)):
            if d.get("non_vide") and len(v) == 0:
                return False
            if len(v) > 3 * d["long_max"] + 5:
                return False
            el = _sortes_elements(v)
            if "elements" in d and el and not el <= (d["elements"] | ({"float"} if "int" in d["elements"] else set())
                                                     | ({"int"} if "float" in d["elements"] else set())):
                return False
            if "el_min" in d and isinstance(v, (list, tuple, set)):
                for x in v:
                    if _nombre(x) and (d["el_min"] >= 0 and x < 0 or abs(x) > 10 * d["el_max_abs"] + 10):
                        return False
    return True


def masque_coherent(tache: dict, appels: list[str]) -> list[bool]:
    """Par entrée tirée (texte de l'appel), vrai quand elle est cohérente avec ce que les tests et l'énoncé montrent (voir l'en-tête)."""
    from code_sachable.accord import _args_de_l_appel
    dom = domaine(tache)
    out = []
    for a in appels:
        args = _args_de_l_appel(a)
        out.append(bool(dom is not None and args is not None and _coherent(args, dom)))
    return out


def violations_riches(tache: dict, comp: dict, props: list | None = None, masque: list[bool] | None = None) -> list[int]:
    """Par programme, le nombre de (propriété de la batterie riche, entrée) où sa sortie la contredit — seulement sur les entrées où
    `masque` est vrai (toutes si None)."""
    from code_sachable.accord import _args_de_l_appel
    from code_sachable.juge_strict import _relire
    props = batterie_riche(tache) if props is None else props
    if not props:
        return [0] * len(comp["cles"])
    args = [_args_de_l_appel(a) for a in comp["appels"]]
    out = []
    for vals in comp.get("valeurs") or [[None] * len(args)] * len(comp["cles"]):
        n = 0
        for k, (a, x) in enumerate(zip(args, vals)):
            if a is None or x is None or (masque is not None and not masque[k]):
                continue
            s = _relire(x)
            for _, _, f in props:
                try:
                    v = f(a, s)
                except Exception:  # noqa: BLE001
                    v = None
                n += v is False
        out.append(n)
    return out


def exceptions_coherentes(comp: dict, masque: list[bool]) -> list[float]:
    """Par programme, la part des entrées cohérentes où il lève (clé « ! ») ; 0 sans entrée cohérente."""
    idx = [k for k, m in enumerate(masque) if m]
    out = []
    for cles in comp["cles"]:
        if not idx:
            out.append(0.0)
            continue
        out.append(sum(1 for k in idx if k < len(cles) and cles[k] == "!") / len(idx))
    return out


def type_commun_attendu(tache: dict) -> str | None:
    """Le type Python commun des sorties attendues des assertions visibles (`bool`, `int`, `float`, `str`, `list`, `tuple`, `dict`,
    `set`…), None s'ils diffèrent ou si rien n'est lisible. MBPP 502 (`find(3, 3) == 0`…) → « int »."""
    ts = {_sorte(s) for _, s in couples_visibles(tache)}
    return next(iter(ts)) if len(ts) == 1 else None


def ecart_de_type(tache: dict, valeurs: list, attendu: str | None = None) -> float:
    """La part des sorties (valeurs rendues sur les entrées tirées, en texte) dont le type Python n'est pas celui des sorties attendues.
    MBPP 502 : `math.remainder(n, m)` rend 1.0, 2.0… là où les tests attendent des entiers → 1,0 ; `n % m` → 0,0. Une valeur coupée à
    160 caractères (collectes du lot 3) n'est pas comptée. 0 sans type commun."""
    from code_sachable.juge_strict import _relire
    attendu = attendu if attendu is not None else type_commun_attendu(tache)
    if attendu is None:
        return 0.0
    n, k = 0, 0
    for x in valeurs:
        if not isinstance(x, str) or len(x) >= 160:
            continue
        v = _relire(x)
        if isinstance(v, str) and not (x[:1] in "'\"" or x.startswith(("b'", 'b"'))):
            continue                      # une valeur non littérale (texte brut du bac)
        n += 1
        k += _sorte(v) != attendu
    return k / n if n else 0.0


# ═══════════════════════════════ l'invariance par permutation ═══════════════════════════════

def annonce_un_agregat(tache: dict) -> bool:
    """Vrai quand l'énoncé annonce un agrégat et rien qui dépende de l'ordre : MBPP 514 (« find the summation of tuple elements ») → vrai ;
    « find the first repeated element » → faux."""
    e = (tache.get("enonce") or "").lower()
    return bool(_AGREGAT.search(e)) and not _ORDRE.search(e)


def entrees_permutees(tache: dict, entrees: list[tuple[str, str]], n: int = 30) -> tuple[list[str], list[int]]:
    """Pour les n premières entrées tirées qui ont un argument liste ou n-uplet d'au moins 2 éléments distincts : le même appel avec cet
    argument retourné. Rend (appels, indice de l'entrée d'origine). Vide si l'énoncé n'annonce pas d'agrégat."""
    from code_sachable.accord import _args_de_l_appel
    if not annonce_un_agregat(tache):
        return [], []
    appels, origine = [], []
    for k, (a, _) in enumerate(entrees):
        if len(appels) >= n:
            break
        args = _args_de_l_appel(a)
        if args is None:
            continue
        for i, v in enumerate(args):
            if isinstance(v, (list, tuple)) and len(v) >= 2 and list(v) != list(v)[::-1]:
                nouv = list(args)
                nouv[i] = type(v)(list(v)[::-1])
                appels.append(f"{tache['entree']}({', '.join(repr(x) for x in nouv)})")
                origine.append(k)
                break
    return appels, origine


def violations_d_invariance(cles_origine: list[str], cles_permutees: list[str], origine: list[int]) -> int:
    """Le nombre d'entrées permutées où le programme rend autre chose que sur l'entrée d'origine (les exceptions ne comptent pas)."""
    n = 0
    for k, c in zip(origine, cles_permutees):
        if k < len(cles_origine) and c != "!" and cles_origine[k] != "!" and c != cles_origine[k]:
            n += 1
    return n


# ═══════════════════════════════ le refus ═══════════════════════════════

def verdict_de_refus(tache: dict, programme: str, bac, entrees: list[tuple[str, str]] | None = None, comp: dict | None = None,
                     seuil_exceptions: float | None = None, par_batterie: bool | None = None) -> dict:
    """Le refus d'un vert, sans la référence (voir l'en-tête). Rend {"refus", "raison", "violations", "exceptions_coherentes",
    "coherentes"}. `comp` : le comportement déjà calculé (sinon le programme est exécuté sur 200 entrées tirées)."""
    from code_sachable.accord import entrees_sans_reference
    from code_sachable.concours import comportements_lot
    seuil = SEUIL_EXCEPTIONS if seuil_exceptions is None else seuil_exceptions
    par_b = REFUS_PAR_BATTERIE if par_batterie is None else par_batterie
    if comp is None:
        ent = entrees if entrees is not None else entrees_sans_reference(tache, 200)
        comp = comportements_lot(tache, [programme], bac, ent)
    masque = masque_coherent(tache, comp["appels"])
    vio = violations_riches(tache, comp, masque=masque)[0] if comp["cles"] else 0
    exc = exceptions_coherentes(comp, masque)[0] if comp["cles"] else 0.0
    litt = 0
    if REFUS_LITTERAL_UN_EXEMPLE and len(tache.get("tests") or []) <= 1:
        from code_sachable.departage import litteral_d_exemple
        litt = litteral_d_exemple(tache, programme)
    raison = ""
    if par_b and vio > 0:
        raison = f"contredit la batterie riche sur {vio} (propriété, entrée cohérente)"
    elif exc > seuil:
        raison = f"lève sur {exc:.0%} des entrées cohérentes"
    elif litt:
        raison = "écrit un littéral de l'unique exemple, absent de l'énoncé"
    return {"refus": bool(raison), "raison": raison, "violations": vio, "exceptions_coherentes": round(exc, 4),
            "coherentes": sum(masque)}
