"""Lot 2 de PLAN-RAISONNEMENT, points 2 et 3 : le CONCOURS des propositions — compositions d'I5, appels du calque des effets d'I1 et
composés de takalaya (`composes.py`) proposés ensemble AVANT la recherche, puis départagés SANS la référence.

À quoi ça sert. Sur MBPP test (passe du 4 novembre, `docs/rapports-agents/2026-11-03-assemblage-minuit.md`), les compositions d'I5 seules
font 75 justes au juge strict, I1 seul 59, et la réunion de leurs justes 89 ; mais essayer I1 d'abord fait perdre des justes des
compositions (MBPP 518 sur la validation : `math.isqrt(num)` d'I1, vert et faux, passe avant `math.sqrt(max(num, 0))`), et 64 % des verts
rendus par les compositions sont faux. Un programme proposé n'est plus rendu parce qu'il est le premier vert : tous les proposés sont
essayés, et les verts sont départagés.

Définitions, sur des cas réels.
- **Un proposé** : un corps `return <expression>` venu d'une SOURCE — « compositions » (I5, `compositions.propositions_de_retour`, une
  expression de 1 à 3 opérations calculée sur les entrées des tests), « effets » (I1, un appel de bibliothèque exact sur les trois couples),
  « composés » (un gabarit du calque `composés` de takalaya, vu dans les fonctions d'entraînement, instancié avec les paramètres), et, avec
  `--accord`, « recherche » (un vert de la recherche d'I2).
- **Les entrées tirées** : `accord.entrees_sans_reference(tache, n)` (le générateur du juge strict appliqué aux seules assertions visibles,
  autre graine, aucune sortie lue), ici n = 200 (I6 en prenait 100 ; le point 3 du lot demande plus d'entrées pour séparer deux verts).
- **Le comportement** d'un vert = la liste de ses sorties sur ces entrées ; **une classe** = les verts de même comportement. MBPP 249
  (« intersection of two arrays ») : `[x for x in array_nums1 if x in array_nums2]` et `[x for x in array_nums2 if x in array_nums1]`
  rendent les mêmes valeurs sur les trois tests (les deux listes y sont triées) et se séparent sur `([3, 1, 2], [2, 3])` : `[3, 2]` contre
  `[2, 3]` — deux classes.
- **La batterie** (I6, `accord.batterie`) : les propriétés que l'énoncé annonce et que les trois tests confirment ; une **violation** = une
  entrée tirée où la sortie du vert la contredit (MBPP 404 « minimum », `return a` sur `minimum(8, 2)` rend 8 > 2).
- **Le littéral recopié** (`accord.recopie_un_litteral`) : le vert contient un littéral des tests absent de l'énoncé (`x // 383`).
- **La fréquence du corpus pour l'énoncé** d'un vert `return E` : E est ramené à son gabarit (`composes.gabarit_d_expression` : paramètres
  → A, B dans l'ordre de lecture) ; si le gabarit est un composé du calque, sa fréquence = (mots de la tâche partagés avec les mots des
  noms de fonctions où il apparaît, compte). MBPP 249 : `[x for x in A if x in B]` est un composé (compte 3, mot « intersection » 1) ;
  quelle liste est A dépend de l'ordre des paramètres : `array_nums2` lu d'abord donne le gabarit `[x for x in A if x in B]` avec
  A = 2ᵉ paramètre — la fréquence est comptée sur le gabarit ET l'ordre (`ordre` : A lu en premier = 1ᵉʳ paramètre ou non).

**La règle de départage retenue, « relecteur_cout_constantes_masse »** (`departager_traits`, réglée sur MBPP train — 372 tâches, sans les
références de MBPP train dans les bases — et vérifiée sur MBPP validation, voir le rapport du lot 2) ; chaque filtre n'écarte que s'il reste
quelque chose :
1. le moins de violations de la batterie ;
2. la sorte attendue (`accord.type_attendu_respecte`) ;
3. pas de littéral recopié des tests ;
4. le moins d'exceptions sur les entrées tirées (« ! ») — quand l'écart au meilleur est au moins `EXCEPTIONS_ECART` de la part des
   entrées (une exception de plus sur 200 ne compte pas : une entrée tirée peut être hors du domaine de la fonction) ;
5. puis, entre les classes, l'ordre lexicographique de : le RELECTEUR (`relecteur` : mots des noms appelés que l'énoncé écrit,
   `bisect_left` → « left ») ; la PLUS PETITE composition de la classe (nombre d'opérations, `compositions.nombre_d_operations`) ; le
   moins de CONSTANTES qui ne viennent ni de l'énoncé ni de {0, 1} (`constantes_hors_enonce` : MBPP 518, `math.sqrt(max(num, 0))` avant
   `math.sqrt(max(num, 2))`, faux) ; la MASSE de la classe (Σ 2^−coût de ses membres : un comportement que plusieurs expressions courtes distinctes écrivent) ; la fréquence
   du corpus pour l'énoncé ; le rang de la classe dans l'ordre des sources (compositions, puis effets, puis composés, puis recherche).
Dans la classe : le programme le plus simple (le moins de nœuds), puis le premier. Les autres règles de `REGLES` restent appelables
(« concours » : sources distinctes d'abord, la première écrite ; « premier » : le premier vert dans l'ordre des sources).

INTERFACE :
- `concourir(tache, bac, k_compositions=5, k_effets=5, k_composes=5, entrees=200, regle=REGLE) -> dict` :
  {"proposes": [{"corps", "programme", "source", "rang", "cout", "texte"}…], "verts": [indices], "classes": n, "gagnant": indice | None,
  "programme": texte du gagnant | None, "essayes": nombre de programmes essayés, "secondes", "details": par vert {violations, type_ok,
  magique, exceptions, frequence, classe}}.
- `departager(tache, proposes, verts, comp, regle) -> int | None` : la règle seule (pour l'accord, `systeme.resoudre_avec_accord`).
- `solveur_concours(T, budget, temps, k_compositions, k_effets, k_composes, regle, lignes, **reglages_i2)` : le solveur d'I5 (gabarits de ligne
  si `lignes`) dont les propositions essayées avant la recherche sont celles du concours : le gagnant est le premier programme essayé ; sans
  vert proposé, la recherche d'I2 continue comme avant. `essayes` compte TOUS les proposés essayés (budget honnête).
  Option de `systeme.py` : `--concours` (avec `--compositions K`, `--effets K`, `--composes K`) ; `--ordre-effets compositions`
  (sans `--concours`) = l'ordre seul : compositions d'abord, puis I1.
- Lot 4 : `concourir(…, k_corps=0, k_boucles=0, exclure=None)`, `solveur_concours(…, k_corps=0, k_boucles=0)` : deux sources de plus,
  « corps » (`corps.py` : corps entiers des fonctions d'entraînement qui ressemblent, adaptés, une feuille changée au plus) et
  « boucles » (`boucles.py` : boucles à trous remplis contre les valeurs intermédiaires déduites de la sortie) ; seuls leurs verts sont
  proposés, mais tous leurs candidats criblés comptent dans `essayes` et sont pris sur le budget de la recherche qui suit ; un gagnant
  venu des seules sources neuves attend la recherche d'I2 (réserve). Chaque vert reçoit aussi les traits de texte du lot 4
  (`departage_lot4.traits_texte` : indice littéral, instructions, signes, coût d'un corps). Sans ces options : le comportement du lot 3.
- Ligne de commande (développement, MBPP train / validation) : `python -m code_sachable.concours collecter --cote train` (tous les verts
  des proposés, avec leurs traits et le verdict du juge strict de chaque classe) ; `… regles <fichier>` (chaque règle de départage relue
  sur les verts collectés).
"""

from __future__ import annotations

import ast
import json
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parent.parent
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

DONNEES = RACINE_POC / "data" / "raisonnement" / "lot2"
SOURCES = ("compositions", "effets", "composes", "corps", "boucles", "recherche")   # lot 4 : « corps », « boucles »
ENTREES = 200
TOLERER_TIREES = True        # les compositions gardent une expression qui échoue sur une entrée tirée (`compositions.__composer`, `tol`)
EXCEPTIONS_ECART = 0.05
REGLE = "relecteur_cout_constantes_masse"
REGLES = ("premier", "batterie", "concours", "concours_sans_sources", "concours_sans_exceptions", "concours_cout_d_abord",
          "concours_frequence_d_abord", "concours_sans_frequence", "relecteur_cout", "relecteur_sources_cout", "cout_relecteur",
          "masse", "relecteur_masse", "relecteur_cout_masse", "relecteur_cout_constantes", "relecteur_cout_constantes_masse",
          "relecteur_cout_masse_exc1", "cout_relecteur_exc1", "relecteur_cout_masse_sansexc", "cout_relecteur_sansexc")


def mots_d_un_identifiant(nom: str) -> list[str]:
    """Les mots d'un nom écrit dans un programme, en minuscules : `bisect_left` → bisect, left ; `isdigit` → isdigit ; `swapcase` →
    swapcase (un nom sans séparateur reste un mot)."""
    return [m.lower() for m in re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])", nom or "") if len(m) >= 3]


def relecteur(tache: dict, programme: str) -> int:
    """Le relecteur du lot 2 : combien de mots DISTINCTS des noms que le programme appelle ou lit (hors paramètres et nom de la fonction ;
    noms coupés en mots, `bisect_left` → bisect, left) l'énoncé écrit (un mot de l'énoncé d'au moins 3 lettres qui en est un préfixe ou
    l'inverse : « sort » / `sorted`, « left » / `left`). MBPP train 736 (« locate the left insertion point ») : `bisect.bisect_left(a, x)`
    → 1 (left), `bisect.bisect_right(a, x)` → 0. Celui d'I6 (`accord.noms_de_l_enonce`) ne coupe pas les noms : `bisect_left` n'y compte
    pas."""
    try:
        arbre = ast.parse(programme)
    except SyntaxError:
        return 0
    params = {p.lstrip("*") for p in tache.get("parametres") or []}
    mots_p = set()
    for n in ast.walk(arbre):
        if isinstance(n, ast.Name) and n.id not in params and n.id != tache.get("entree"):
            mots_p.update(mots_d_un_identifiant(n.id))
        elif isinstance(n, ast.Attribute):
            mots_p.update(mots_d_un_identifiant(n.attr))
        elif isinstance(n, ast.keyword) and n.arg:
            mots_p.update(mots_d_un_identifiant(n.arg))
    mots_e = {m for m in re.findall(r"[a-z]+", (tache.get("enonce") or "").lower()) if len(m) >= 3}
    return sum(1 for m in mots_p if any(e.startswith(m) or m.startswith(e) for e in mots_e))


def constantes_hors_enonce(tache: dict, programme: str) -> int:
    """Les littéraux numériques du corps qui ne sont ni 0, ni 1, ni un nombre écrit dans l'énoncé : MBPP train 764 (« count numeric
    values in a given string »), `max(1, 10 // len(str))` → 1 (le 10) ; `len([x for x in str if x.isdigit()])` → 0."""
    from code_sachable.compositions import constantes_de_l_enonce
    e = _expression_rendue(programme)
    if e is None:
        return 0
    enonce = set(constantes_de_l_enonce(tache.get("enonce", "")))
    n = 0
    for c in ast.walk(e):
        if isinstance(c, ast.Constant) and type(c.value) in (int, float) and c.value not in (0, 1) and str(c.value) not in enonce:
            n += 1
    return n


# ═══════════════════════════════ 1. les proposés ═══════════════════════════════

def _programme(tache: dict, corps: str) -> str | None:
    prog = f"def {tache['entree']}({', '.join(tache['parametres'])}):\n{corps}"
    try:
        return ast.unparse(ast.parse(prog)) + "\n"
    except SyntaxError:
        return None


def _expression_rendue(programme: str):
    """L'expression E d'un corps `return E` (imports à part), ou None."""
    try:
        arbre = ast.parse(programme)
    except SyntaxError:
        return None
    f = next((n for n in arbre.body if isinstance(n, ast.FunctionDef)), None)
    if f is None:
        return None
    corps = [s for s in f.body if not isinstance(s, (ast.Import, ast.ImportFrom))]
    if len(corps) == 1 and isinstance(corps[0], ast.Return) and corps[0].value is not None:
        return corps[0].value
    return None


def cout_d_un_programme(programme: str) -> int:
    """Le nombre d'opérations de l'expression rendue (`return sorted(set(A))` → 2) ; 99 pour un corps qui n'est pas `return E`. Un vert de
    la recherche est d'abord ramené à sa forme réduite (I6, `accord.forme_reduite`) : `v2 = [v1 for v1 in b if v1 in a]` / `return v2`
    → `return [v1 for v1 in b if v1 in a]`, coût 2."""
    from code_sachable.compositions import nombre_d_operations
    e = _expression_rendue(programme)
    if e is None:
        try:
            from code_sachable.accord import forme_reduite
            corps = forme_reduite(programme)
            arbre = ast.parse(corps)
            if len(arbre.body) == 1 and isinstance(arbre.body[0], ast.Return) and arbre.body[0].value is not None:
                e = arbre.body[0].value
        except Exception:  # noqa: BLE001
            e = None
    return nombre_d_operations(e) if e is not None else 99


def proposes_des_effets(tache: dict, bac, k: int, solveur=None) -> list[str]:
    """Les corps des k premières propositions exactes du calque des effets d'I1, filtrées comme dans `recherche_valeurs` (aucune quand les
    sorties sont booléennes ; aucune qui recopie un littéral des tests, `L0`…). Remplit `solveur.noms_effets` s'il est donné (les noms
    d'opération offerts à `--lam-e`)."""
    from code_sachable.recherche_valeurs import _effets, lire_but, programme_d_effet
    but = lire_but(tache)
    couples = []
    for args, att in zip(but["entrees"], but["attendus"]):
        if att is None:
            continue
        try:
            couples.append((list(ast.literal_eval(args)), ast.literal_eval(att)))
        except (ValueError, SyntaxError, TypeError, MemoryError, RecursionError):
            continue
    if not couples or len({len(e) for e, _ in couples}) != 1:
        return []
    E = _effets()
    if E is None:
        return []
    litteraux = list(tache.get("litteraux") or [])
    try:
        litt = [ast.literal_eval(x) for x in litteraux]
    except (ValueError, SyntaxError):
        litt = []
    try:
        props = E.operations_pour_couples(couples, k=20, litteraux=litt, bac=bac)
    except Exception:  # noqa: BLE001 — une erreur du calque des effets n'arrête pas le concours
        return []
    if solveur is not None and hasattr(solveur, "noms_effets"):
        for p in props:
            solveur.noms_effets.add(p.op.rsplit(".", 1)[-1])
            for m in (p.variante.split("+") if p.variante else []):
                if m.startswith("k:"):
                    solveur.noms_effets.add(m[2:])
    if all(isinstance(s, bool) for _, s in couples):
        return []
    sortie = []
    for p in props:
        if len(sortie) >= k:
            break
        if not p.toutes_exactes or re.search(r"(?<![\w.])L\d", p.texte):
            continue
        corps = programme_d_effet(p.texte, tache["parametres"], litt)
        if corps:
            sortie.append(corps)
    return sortie


def rassembler(tache: dict, bac, k_compositions: int, k_effets: int, k_composes: int, solveur=None, stats=None,
               tolerer_tirees: bool = TOLERER_TIREES, k_corps: int = 0, k_boucles: int = 0, exclure: set | None = None) -> list[dict]:
    """Les proposés des trois sources, dans l'ordre compositions → effets → composés, sans doublon (même programme normalisé).
    Lot 4 : `k_corps` (corps entiers des fonctions d'entraînement qui ressemblent, `corps.py`, k = candidats criblés) et `k_boucles`
    (boucles à trous remplis contre des valeurs intermédiaires, `boucles.py`, k = verts gardés) ajoutent les sources « corps » et
    « boucles » ; seuls leurs verts deviennent des proposés, et le nombre de candidats criblés est compté dans `stats` (« criblés corps »,
    « criblés boucles ») pour le budget. `exclure` : identifiants (et textes de corps) à ne pas proposer (la tâche elle-même quand on
    collecte sur les données d'entraînement)."""
    stats = stats if stats is not None else Counter()
    brut: list[tuple[str, str, int]] = []
    if k_compositions:
        try:
            from code_sachable.compositions import propositions_de_retour
            for i, c in enumerate(propositions_de_retour(tache, bac, k=k_compositions, tolerer_tirees=tolerer_tirees)):
                brut.append(("compositions", c, i + 1))
        except Exception:  # noqa: BLE001
            stats["compositions en erreur"] += 1
    if k_effets:
        try:
            for i, c in enumerate(proposes_des_effets(tache, bac, k_effets, solveur)):
                brut.append(("effets", c, i + 1))
        except Exception:  # noqa: BLE001
            stats["effets en erreur"] += 1
    if k_composes:
        try:
            from code_sachable.composes import candidats_composes
            for i, c in enumerate(candidats_composes(tache, bac, k=k_composes)):
                brut.append(("composes", c["corps"], i + 1))
        except Exception:  # noqa: BLE001
            stats["composés en erreur"] += 1
    if k_corps:
        try:
            from code_sachable.corps import candidats_corps
            cs, n = candidats_corps(tache, bac, k=k_corps, exclure=exclure)
            stats["criblés corps"] += n
            for i, c in enumerate(cs):
                brut.append(("corps", c, i + 1))
        except Exception:  # noqa: BLE001
            stats["corps en erreur"] += 1
    if k_boucles:
        try:
            from code_sachable.boucles import candidats_boucles
            cs, n = candidats_boucles(tache, bac, k=k_boucles, exclure=exclure)
            stats["criblés boucles"] += n
            for i, c in enumerate(cs):
                brut.append(("boucles", c, i + 1))
        except Exception:  # noqa: BLE001
            stats["boucles en erreur"] += 1
    out, vus = [], {}
    for source, corps, rang in brut:
        prog = _programme(tache, corps)
        if prog is None:
            continue
        if prog in vus:
            out[vus[prog]]["sources"].append(source)
            continue
        vus[prog] = len(out)
        out.append({"corps": corps, "programme": prog, "source": source, "sources": [source], "rang": rang,
                    "cout": cout_d_un_programme(prog)})
    return out


# ═══════════════════════════════ 2. les comportements, en un seul lot ═══════════════════════════════

def comportements_lot(tache: dict, programmes: list[str], bac, entrees: list[tuple[str, str]]) -> dict:
    """La sortie de `accord.comportements` (mêmes clés : appels, niveaux, cles, sortes, valeurs), calculée en un seul programme pour tous
    les verts : chacun est renommé `__c<i>` et les appels `f(...)` deviennent `__c<i>(...)` ; par morceaux de 400 appels. Un programme
    qui ne se charge pas avec les autres (le lot entier lève à l'`exec`) fait repasser par `accord.comportements` (un par un)."""
    from code_sachable.accord import cle_de_sortie, comportements, sorte_de_sortie
    from code_sachable.juge_strict import NORMALISEUR
    appels = [a for a, _ in entrees]
    if not programmes or not appels:
        return {"appels": appels, "niveaux": [n for _, n in entrees], "cles": [[] for _ in programmes],
                "sortes": [[] for _ in programmes], "valeurs": [[] for _ in programmes]}
    nom = tache["entree"]
    morceaux = []
    for i, p in enumerate(programmes):
        try:
            arbre = ast.parse(p)
        except SyntaxError:
            return comportements(tache, programmes, bac, entrees)
        for n in arbre.body:
            if isinstance(n, ast.FunctionDef) and n.name == nom:
                n.name = f"__c{i}"
        morceaux.append(ast.unparse(arbre))
    programme = (tache.get("setup") or "") + "\n" + "\n".join(morceaux) + "\n" + NORMALISEUR
    tous = []
    for i in range(len(programmes)):
        for a in appels:
            tous.append(f"__normaliser__({'__c' + str(i)}{a[len(nom):]})" if a.startswith(nom + "(") else "None")
    from code_sachable.accord import DELAI_COMPORTEMENT
    ancien = bac.delai
    res = []
    try:
        bac.delai = DELAI_COMPORTEMENT
        for d in range(0, len(tous), 400):
            r = bac.appels(programme, tous[d:d + 400], delai_programme=5.0)
            if isinstance(r, str):
                return comportements(tache, programmes, bac, entrees)
            res.extend(r)
    finally:
        bac.delai = ancien
    n = len(appels)
    cles, sortes, valeurs = [], [], []
    for i in range(len(programmes)):
        rs = res[i * n:(i + 1) * n]
        cles.append([cle_de_sortie(e, x) for e, x in rs])
        sortes.append([sorte_de_sortie(e, x) for e, x in rs])
        valeurs.append([x if e == "valeur" else None for e, x in rs])
    return {"appels": appels, "niveaux": [nv for _, nv in entrees], "cles": cles, "sortes": sortes, "valeurs": valeurs}


# ═══════════════════════════════ 3. le départage ═══════════════════════════════

def frequence_pour_l_enonce(tache: dict, programme: str) -> tuple[int, int, int]:
    """(mots de la tâche partagés avec les mots du composé, compte du composé, compte du composé lu dans le MÊME ordre de paramètres) pour
    le gabarit de l'expression rendue ; (0, 0, 0) si elle n'est pas un composé du calque. Le gabarit nomme A le premier paramètre LU :
    les deux écritures de MBPP 249 ont le même gabarit `[x for x in A if x in B]` ; l'ordre les sépare (`composes.ordre_de_lecture` :
    « 01 » pour `[x for x in array_nums1 if x in array_nums2]`, « 10 » pour l'autre), et le calque compte chaque ordre (le corpus lit
    « 01 » dans les 6 fonctions de ce gabarit, dont `intersection(a, b)` et `list_intersection(l1, l2)` de la fabrique)."""
    from code_sachable.composes import gabarit_d_expression, mots_de_la_tache, ordre_de_lecture
    e = _expression_rendue(programme)
    if e is None:
        return (0, 0, 0)
    params = [p.lstrip("*") for p in tache["parametres"]]
    g = gabarit_d_expression(e, params)
    if g is None:
        return (0, 0, 0)
    table = _table_des_gabarits()
    x = table.get(g[0])
    if x is None:
        return (0, 0, 0)
    mots = mots_de_la_tache(tache)
    return (sum(min(c, 3) for w, c in x.mots.items() if w in mots), x.compte, x.ordres.get(ordre_de_lecture(e, params), 0))


_TABLE: list = []


def _table_des_gabarits() -> dict:
    if not _TABLE:
        from code_sachable.composes import gabarits
        _TABLE.append({g.texte: g for g in gabarits()})
    return _TABLE[0]


def ordre_des_parametres(tache: dict, programme: str) -> int:
    """1 quand l'expression rendue lit ses paramètres dans l'ordre de la signature (MBPP 249 : `[x for x in array_nums1 if x in
    array_nums2]` → 1 ; `[x for x in array_nums2 if x in array_nums1]` → 0)."""
    e = _expression_rendue(programme)
    if e is None:
        return 1
    params = [p.lstrip("*") for p in tache["parametres"]]
    lus = []
    for n in sorted((n for n in ast.walk(e) if isinstance(n, ast.Name) and n.id in params), key=lambda n: (n.lineno, n.col_offset)):
        if n.id not in lus:
            lus.append(n.id)
    rangs = [params.index(x) for x in lus]
    return int(rangs == sorted(rangs))


def traits(tache: dict, proposes: list[dict], verts: list[int], comp: dict) -> list[dict]:
    """Par vert (dans l'ordre de `verts`) : violations de la batterie, sorte attendue, littéral recopié, part d'exceptions sur les entrées
    tirées, classe (comportement), fréquence du corpus pour l'énoncé, ordre des paramètres, nœuds."""
    from code_sachable.accord import batterie, noeuds, recopie_un_litteral, type_attendu_respecte, violations
    from code_sachable.departage_lot4 import traits_texte
    props = batterie(tache)
    vio = violations(tache, comp, props)
    out = []
    for j, i in enumerate(verts):
        p = proposes[i]
        cles = comp["cles"][j]
        n_e = len(cles) or 1
        out.append({"violations": vio[j], "type_ok": type_attendu_respecte(tache, comp["sortes"][j]),
                    "magique": recopie_un_litteral(tache, p["programme"]), "exceptions": sum(1 for c in cles if c == "!") / n_e,
                    "classe": hash(tuple(cles)), "frequence": frequence_pour_l_enonce(tache, p["programme"]),
                    "ordre": ordre_des_parametres(tache, p["programme"]), "noeuds": noeuds(p["programme"]),
                    "sources": sorted(set(p["sources"])), "cout": p["cout"], "rang_global": i,
                    "relecteur": relecteur(tache, p["programme"]), "constantes": constantes_hors_enonce(tache, p["programme"]),
                    **traits_texte(tache, p["programme"])})       # lot 4 : indice littéral, nombre d'instructions (`departage_lot4`)
    return out


def departager_traits(tr: list[dict], regle: str = REGLE, refus: bool = False) -> int | None:
    """L'indice (dans `tr`) du vert rendu par la règle (voir l'en-tête). `tr` dans l'ordre des proposés (compositions → effets → composés →
    recherche).
    Lot 3 : `refus=True` retire d'abord les verts que `departage.est_refuse` refuse (batterie riche contredite sur une entrée cohérente,
    exceptions sur les entrées cohérentes) ; s'il n'en reste aucun, None (« pas de solution »). `regle="appris"` (ou « appris:<nom> ») : le
    score appris de `departage.py` au lieu de l'ordre fixe des critères ; avec `departage.SEUIL_REFUS` posé, un gagnant de probabilité plus
    basse est refusé aussi (seulement si `refus`). Les règles d'avant sont inchangées quand `refus=False`."""
    if not tr:
        return None
    if refus or regle.startswith("appris"):
        from code_sachable import departage
        garde = [k for k in range(len(tr)) if not (refus and departage.est_refuse(tr[k]))]
        if not garde:
            return None
        sous = [tr[k] for k in garde]
        if regle.startswith("appris"):
            j, p = departage.choisir(sous, regle)
            if j is None or (refus and departage.SEUIL_REFUS is not None and p < departage.SEUIL_REFUS):
                return None
            return garde[j]
        j = departager_traits(sous, regle)
        return None if j is None else garde[j]
    ind = list(range(len(tr)))
    if regle == "premier":
        return 0

    def filtre(f):
        nonlocal ind
        g = [k for k in ind if f(k)]
        ind = g or ind

    sans_exc = regle.endswith("_sansexc")
    if sans_exc:
        # variante : sans le filtre des exceptions (MBPP train 827 : `sum([x[C] for x in list1])`, juste, lève IndexError sur 34 % des
        # entrées tirées où la colonne C n'existe pas — la référence aussi)
        regle = regle[:-len("_sansexc")]
    exc_d_abord = regle.endswith("_exc1")
    if exc_d_abord:
        # variante : les exceptions sur les entrées tirées AVANT la batterie (MBPP train 948 : la classe juste a 22 violations d'une
        # batterie mal annoncée, une classe fausse 13 violations mais 48 % d'exceptions)
        regle = regle[:-len("_exc1")]
        me = min(tr[k]["exceptions"] for k in ind)
        filtre(lambda k: tr[k]["exceptions"] < me + EXCEPTIONS_ECART)
    m = min(tr[k]["violations"] for k in ind)
    filtre(lambda k: tr[k]["violations"] == m)
    filtre(lambda k: tr[k]["type_ok"])
    if regle == "batterie":
        return ind[0]
    filtre(lambda k: not tr[k]["magique"])
    if regle != "concours_sans_exceptions" and not exc_d_abord and not sans_exc:
        me = min(tr[k]["exceptions"] for k in ind)
        filtre(lambda k: tr[k]["exceptions"] < me + EXCEPTIONS_ECART)
    classes: dict = defaultdict(list)
    for k in ind:
        classes[tr[k]["classe"]].append(k)

    def cle(ks):
        sources = len({s for k in ks for s in tr[k]["sources"]})
        cout = min(tr[k]["cout"] for k in ks)
        freq = max((tr[k]["frequence"][0], tr[k]["frequence"][1] > 0,
                    tr[k]["frequence"][2] if len(tr[k]["frequence"]) > 2 else tr[k]["ordre"]) for k in ks)
        rang = min(ks)
        relu = max(tr[k].get("relecteur", 0) for k in ks)
        cst = min(tr[k].get("constantes", 0) for k in ks)
        masse = round(sum(2.0 ** -min(tr[k]["cout"], 30) for k in ks), 6)
        if regle == "relecteur_cout":
            return (relu, -cout, sources, freq, -rang)
        if regle == "relecteur_sources_cout":
            return (relu, sources, -cout, freq, -rang)
        if regle == "cout_relecteur":
            return (-cout, relu, sources, freq, -rang)
        if regle == "masse":
            return (masse, -cout, freq, -rang)
        if regle == "relecteur_masse":
            return (relu, masse, -cout, freq, -rang)
        if regle == "relecteur_cout_masse":
            return (relu, -cout, masse, freq, -rang)
        if regle == "relecteur_cout_constantes":
            return (relu, -cout, -cst, sources, freq, -rang)
        if regle == "relecteur_cout_constantes_masse":
            return (relu, -cout, -cst, masse, freq, -rang)
        if regle == "concours_sans_sources":
            return (-cout, freq, -rang)
        if regle == "concours_cout_d_abord":
            return (-cout, sources, freq, -rang)
        if regle == "concours_frequence_d_abord":
            return (freq, sources, -cout, -rang)
        if regle == "concours_sans_frequence":
            return (sources, -cout, -rang)
        return (sources, -cout, freq, -rang)

    meilleure = max(classes.values(), key=cle)
    return min(meilleure, key=lambda k: (tr[k]["noeuds"], k))


def departager(tache: dict, proposes: list[dict], verts: list[int], comp: dict, regle: str = REGLE, refus: bool = False,
               bac=None, entrees: list | None = None) -> int | None:
    """L'indice dans `proposes` du vert rendu (None sans vert). Les traits du lot 3 (`departage.traits_lot3`) sont calculés quand la règle
    est apprise ou que `refus` est demandé (il faut alors `bac` et `entrees`)."""
    tr = traits(tache, proposes, verts, comp)
    if (refus or regle.startswith("appris")) and bac is not None:
        from code_sachable.departage import traits_lot3
        traits_lot3(tache, tr, comp, bac, [proposes[i]["programme"] for i in verts], entrees or [])
    j = departager_traits(tr, regle, refus)
    return None if j is None else verts[j]


def est_vert(etat: str, typ: str) -> bool:
    """Un vert, y compris un vert relevé et caché par `accord.BacQuiContinue` (rendu « rouge », type « vert caché (I6) »)."""
    return etat == "vert" or (etat == "rouge" and str(typ).startswith("vert caché"))


def concourir(tache: dict, bac, k_compositions: int = 5, k_effets: int = 5, k_composes: int = 5, entrees: int = ENTREES,
              regle: str = REGLE, solveur=None, garder_comp: bool = False, tolerer_tirees: bool = TOLERER_TIREES,
              exemples_a_part: bool = False, traits_lot3: bool = False, refus: bool = False, k_corps: int = 0, k_boucles: int = 0,
              exclure: set | None = None) -> dict:
    """Le concours d'une tâche (voir l'en-tête et INTERFACE).
    Lot 3 : `exemples_a_part` — la tâche est lue par `exemples.vue_du_concours` (énoncé sans ses exemples, exemples ajoutés aux
    assertions visibles : un littéral d'exemple n'est plus une constante de l'énoncé, ni pour les compositions ni pour les filtres) ;
    `traits_lot3` — les traits de `departage.traits_lot3` (batterie riche, entrées cohérentes, invariance, accord) sont ajoutés à chaque
    vert (forcé par une règle apprise ou par `refus`) ; `refus` — voir `departager_traits`. Sans gagnant parce que tous les verts sont
    refusés : `refuses` = leur nombre."""
    from code_sachable.accord import entrees_sans_reference
    t0 = time.perf_counter()
    if exemples_a_part:
        from code_sachable.exemples import vue_du_concours
        tache = vue_du_concours(tache)
    if refus or regle.startswith("appris"):
        traits_lot3 = True
    stats: Counter = Counter()
    proposes = rassembler(tache, bac, k_compositions, k_effets, k_composes, solveur, stats, tolerer_tirees, k_corps, k_boucles,
                          exclure)
    # lot 4 : les candidats criblés par les sources « corps » et « boucles » comptent dans le budget (leurs verts sont déjà proposés)
    cribles = stats.get("criblés corps", 0) + stats.get("criblés boucles", 0)
    nouveaux = sum(1 for p in proposes if p["source"] in ("corps", "boucles"))
    sortie = {"proposes": proposes, "verts": [], "classes": 0, "gagnant": None, "programme": None,
              "essayes": len(proposes) + max(0, cribles - nouveaux), "details": [], "stats": dict(stats)}
    if not proposes:
        sortie["secondes"] = round(time.perf_counter() - t0, 2)
        return sortie
    res = bac.tester([p["programme"] for p in proposes], tache["tests"], tache.get("setup", ""), arret_au_premier_vert=False)
    verts = [i for i, (e, ty) in enumerate(res) if est_vert(e, ty)]
    sortie["verts"] = verts
    if verts:
        ent = entrees_sans_reference(tache, entrees)
        comp = comportements_lot(tache, [proposes[i]["programme"] for i in verts], bac, ent)
        tr = traits(tache, proposes, verts, comp)
        if traits_lot3:
            from code_sachable.departage import traits_lot3 as ajouter_traits_lot3
            ajouter_traits_lot3(tache, tr, comp, bac, [proposes[i]["programme"] for i in verts], ent)
        j = departager_traits(tr, regle, refus)
        sortie["details"] = tr
        sortie["classes"] = len({x["classe"] for x in tr})
        if j is None:
            sortie["refuses"] = len(verts)
        else:
            sortie["gagnant"] = verts[j]
            sortie["programme"] = proposes[verts[j]]["programme"]
        if garder_comp:
            sortie["comp"] = comp
            sortie["entrees"] = ent
    sortie["secondes"] = round(time.perf_counter() - t0, 2)
    return sortie


# ═══════════════════════════════ 4. le solveur ═══════════════════════════════

def solveur_concours(T, budget: int = 10_000, temps_max: float = 90.0, k_compositions: int = 5, k_effets: int = 5,
                     k_composes: int = 5, regle: str = REGLE, lignes: bool = False, entrees: int = ENTREES, differer: bool = True,
                     exemples_a_part: bool = False, refus: bool = False, k_corps: int = 0, k_boucles: int = 0, **reglages_i2):
    """Le solveur d'I5 (`lignes.solveur_i5` : la recherche d'I2, plus les gabarits de ligne si `lignes`) dont les programmes essayés AVANT
    la recherche sont ceux du concours. Sans accord : le gagnant est le seul proposé rendu à la recherche (elle l'essaie en premier et
    s'arrête) ; `essayes` est ramené au nombre de proposés essayés par le concours. Avec l'accord (`systeme.resoudre_avec_accord`, le bac
    est un `BacQuiContinue`) : les verts du concours sont déjà relevés par ce bac, rien n'est rendu à la recherche, qui continue jusqu'au
    budget ; le choix final se fait par `departager` sur tous les verts (`moteur._concours` garde les proposés de la tâche).
    `differer` (sans l'accord) : un gagnant qui contredit la batterie d'I6 (au moins une violation sur les entrées tirées) n'est pas rendu
    tout de suite ; la recherche d'I2 tourne avec le budget restant (budget − proposés) et, si elle ne trouve aucun vert, le gagnant est
    rendu à la fin (`par` = « concours (réserve) »). Sur MBPP train (372 tâches, collecte du lot 2), 14 des 15 gagnants qui violent la
    batterie sont faux au juge strict.
    Lot 3 : `regle` peut être « appris » (`departage.py`) ; `exemples_a_part` et `refus`, voir `concourir`. Avec `refus` et sans
    l'accord, la recherche d'I2 qui suit le concours teste ses programmes derrière `departage.BacQuiRefuse` : un vert qu'il refuse lui est
    rendu « rouge » et elle continue ; sans vert accepté, la tâche finit sans réponse (`refus` = la liste des raisons). Avec l'accord, les
    mêmes options passent à `choisir_avec_accord` (par `self._options_concours`)."""
    from code_sachable.lignes import solveur_i5
    R = dict(reglages_i2)
    R.pop("effets", None)
    base = solveur_i5(T, budget, temps_max, lignes=lignes, compositions=1, effets=0, **R)
    Base = type(base)

    class SolveurConcours(Base):
        def propositions_des_effets(self, tache: dict, bac) -> list[str]:
            from code_sachable.accord import BacQuiContinue
            avec_accord = isinstance(bac, BacQuiContinue)
            interne = getattr(bac, "_refus_interne", None)
            c = concourir(tache, interne if interne is not None else bac, k_compositions, k_effets, k_composes, entrees, regle,
                          solveur=self, exemples_a_part=exemples_a_part, refus=refus, k_corps=k_corps, k_boucles=k_boucles)
            self._concours = c
            if c.get("refuses"):
                self.stats["concours : tous les verts refusés"] += 1
            if interne is not None:
                bac.actif = True                  # la recherche qui suit : ses verts passent par le refus
                if c["gagnant"] is not None:
                    bac.acceptes.add(c["proposes"][c["gagnant"]]["programme"])
            self.stats["proposés du concours"] += len(c["proposes"])
            self.stats["verts du concours"] += len(c["verts"])
            if (k_corps or k_boucles) and not avec_accord and c["gagnant"] is None:
                # lot 4 : les candidats criblés des corps et des boucles sont pris sur le budget de la recherche qui suit (sinon un vert
                # de la recherche au rang 900 serait compté au rang 900 + 300 et sortirait du budget de 1 000)
                self.budget = max(0, self._budget_total - c.get("essayes", len(c["proposes"])))
            if avec_accord or c["gagnant"] is None:
                return []
            g = next((x for x in c["details"] if x["rang_global"] == c["gagnant"]), None)
            if (k_corps or k_boucles) and g is not None and set(g["sources"]) <= {"corps", "boucles"}:
                # lot 4 : un gagnant venu SEULEMENT des sources neuves (corps, boucles) attend la recherche d'I2, qui tourne avec le
                # budget restant ; il n'est rendu que si elle ne trouve aucun vert (sur MBPP train, 25 tâches n'avaient de vert que par la
                # recherche : 9 justes par elle, 7 par les sources neuves) — les tâches où le lot 3 avait un vert gardent son vert
                self._reserve = c["gagnant"]
                self.stats["concours : gagnant des sources neuves en réserve"] += 1
                self.budget = max(0, self._budget_total - c.get("essayes", len(c["proposes"])))
                return []
            if differer and g is not None and g["violations"] > 0:
                # le gagnant contredit la batterie : la recherche d'abord, avec le budget restant ; le gagnant en réserve
                self._reserve = c["gagnant"]
                self.stats["concours : gagnant en réserve"] += 1
                self.budget = max(0, self._budget_total - c.get("essayes", len(c["proposes"])))
                return []
            return [c["proposes"][c["gagnant"]]["corps"]]

        def resoudre(self, tache: dict, bac, tests_filtre: list[str], tests_caches: list[str] | None = None) -> dict:
            self._concours = None
            self._reserve = None
            self._budget_total = self.budget
            from code_sachable.accord import BacQuiContinue
            enveloppe = None
            if refus and not isinstance(bac, BacQuiContinue):
                from code_sachable.departage import BacQuiRefuse
                from code_sachable.exemples import vue_du_concours
                enveloppe = BacQuiRefuse(bac, vue_du_concours(tache) if exemples_a_part else tache)
                bac = enveloppe
            try:
                r = super().resoudre(tache, bac, tests_filtre, tests_caches)
            finally:
                self.budget = self._budget_total
            if enveloppe is not None and enveloppe.refus:
                r["refus"] = enveloppe.refus[:5]
                self.stats["verts de la recherche refusés"] += len(enveloppe.refus)
            c = self._concours or {}
            n = c.get("essayes", len(c.get("proposes") or []))       # lot 4 : avec les candidats criblés des corps et des boucles
            from code_sachable.accord import BacQuiContinue
            if c.get("refuses"):
                r.setdefault("refus", []).insert(0, f"concours : {c['refuses']} verts refusés")
            if self._reserve is not None:
                # la recherche a tourné avec le budget restant ; sans vert, le gagnant en réserve est rendu
                r["essayes"] = (r.get("essayes") or 0) + n
                if not r.get("resolu"):
                    p = c["proposes"][self._reserve]
                    r.update(resolu=True, programme=p["programme"], par="concours (réserve)", source=p["source"], fin="réserve")
                else:
                    r["par"] = "recherche (gagnant du concours en réserve)"
            elif not isinstance(bac, BacQuiContinue) and n:
                if c.get("gagnant") is not None and r.get("resolu") and r.get("essayes") == 1:
                    r["essayes"] = n                      # le gagnant : tous les proposés ont été essayés pour le choisir
                    r["par"] = "concours"
                    r["source"] = c["proposes"][c["gagnant"]]["source"]
                elif r.get("essayes") is not None:
                    r["essayes"] += n - (1 if c.get("gagnant") is not None else 0)
            r["concours"] = {"proposes": n, "verts": len(c.get("verts") or []), "classes": c.get("classes", 0),
                             "secondes": c.get("secondes"), "gagnant": c.get("gagnant")}
            return r

    m = SolveurConcours(T, "tuteurs", budget, temps_max)
    m._options_concours = {"regle": regle, "refus": refus, "exemples_a_part": exemples_a_part}
    return m


def choisir_avec_accord(moteur, t: dict, verts: list[dict], bac, entrees: int = ENTREES, regle: str | None = None,
                        refus: bool | None = None, exemples_a_part: bool | None = None) -> dict:
    """Avec l'accord : tous les verts (ceux du concours, relevés par le `BacQuiContinue` aux rangs 1…n, et ceux de la recherche)
    départagés par `departager` ; un vert de la recherche a la source « recherche ». Rend {budget: indice dans `verts`} pour chaque
    budget de `systeme.BUDGETS`, via une fonction `choisir(b)`."""
    from code_sachable.accord import entrees_sans_reference
    o = getattr(moteur, "_options_concours", None) or {}
    # lot 3 : les options du solveur du concours (règle, refus, exemples à part) ; avant le lot 3, toujours la règle par défaut
    regle = regle if regle is not None else o.get("regle", REGLE)
    refus = refus if refus is not None else bool(o.get("refus"))
    exemples_a_part = exemples_a_part if exemples_a_part is not None else bool(o.get("exemples_a_part"))
    if exemples_a_part:
        from code_sachable.exemples import vue_du_concours
        t = vue_du_concours(t)
    c = getattr(moteur, "_concours", None) or {}
    par_prog = {p["programme"]: p for p in c.get("proposes") or []}
    proposes = []
    for v in verts:
        try:
            prog = ast.unparse(ast.parse(v["programme"])) + "\n"
        except SyntaxError:
            prog = v["programme"]
        p = par_prog.get(prog)
        if p is not None:
            proposes.append(dict(p, programme=v["programme"]))
        else:
            proposes.append({"corps": "", "programme": v["programme"], "source": "recherche", "sources": ["recherche"], "rang": 0,
                             "cout": cout_d_un_programme(v["programme"])})
    ent = entrees_sans_reference(t, entrees)
    comp = comportements_lot(t, [p["programme"] for p in proposes], bac, ent)
    tr = traits(t, proposes, list(range(len(proposes))), comp)
    if refus or regle.startswith("appris"):
        from code_sachable.departage import traits_lot3
        traits_lot3(t, tr, comp, bac, [p["programme"] for p in proposes], ent)
    # l'ordre des sources : les proposés d'abord (dans leur ordre), puis la recherche
    ordre = sorted(range(len(tr)), key=lambda k: (SOURCES.index(proposes[k]["source"]), verts[k]["essayes"]))

    def choisir(b: int) -> int | None:
        ks = [k for k in ordre if verts[k]["essayes"] <= b]
        if not ks:
            return None
        j = departager_traits([tr[k] for k in ks], regle, refus)
        return None if j is None else ks[j]

    return {"choisir": choisir, "traits": tr, "comp": comp}


# ═══════════════════════════════ 5. le développement : collecter les verts et relire les règles (MBPP train, validation) ═══════

def _ouvrier(rang: int, ouvriers: int, a: dict, chemin: str) -> None:
    from code_sachable.recherche_valeurs import _borner_memoire, _taches
    _borner_memoire()
    from code_sachable.bac import Bac
    from code_sachable.entrainer import juger_reponse
    from code_sachable.juge_strict import juger_strict, lire_oracle
    if a.get("sans_connues"):
        # réglage sur MBPP train : ni les compositions justes de MBPP train (`compositions.rkyv`), ni les gabarits pris dans ses
        # références (`composes-sans-mbpp.rkyv`)
        import code_sachable.compositions as cm
        from code_sachable.composes import CHEMIN_SANS_MBPP, utiliser_base
        cm._CONNUES[:] = [{}]
        utiliser_base(CHEMIN_SANS_MBPP)
    ts = _taches(a["jeu"], a["cote"], a.get("limite"), a.get("ids"))
    oracle = lire_oracle(a["jeu"])
    with Bac(delai=0.5) as bac, open(chemin, "w", encoding="utf-8") as f:
        for k, t in enumerate(ts):
            if k % ouvriers != rang:
                continue
            try:
                c = concourir(t, bac, a["k_compositions"], a["k_effets"], a["k_composes"], a["entrees"],
                              tolerer_tirees=not a.get("compositions_strictes"))
            except Exception as x:  # noqa: BLE001
                f.write(json.dumps({"id": t["id"], "erreur": f"{type(x).__name__}: {x}"[:300]}, ensure_ascii=False) + "\n")
                continue
            # le verdict du juge strict d'un représentant par classe (le plus simple) ; les autres membres en héritent
            verdicts = {}
            for x in sorted(c["details"], key=lambda d: (d["noeuds"], d["rang_global"])):
                if x["classe"] in verdicts:
                    continue
                p = c["proposes"][x["rang_global"]]["programme"]
                try:
                    js = juger_strict(t, p, bac, oracle[t["id"]]) if t["id"] in oracle else {"juste_strict": None}
                    ja = juger_reponse(t, p, bac).get("juste")
                except Exception as er:  # noqa: BLE001
                    js, ja = {"juste_strict": None, "erreur": str(er)[:100]}, None
                verdicts[x["classe"]] = (js.get("juste_strict"), ja)
            for x in c["details"]:
                x["juste_strict"], x["juste_ancien"] = verdicts.get(x["classe"], (None, None))
                x["classe"] = str(x["classe"])
            ligne = {"id": t["id"], "proposes": [{k: p[k] for k in ("source", "sources", "rang", "cout", "programme")}
                                                  for p in c["proposes"]],
                     "verts": c["verts"], "details": c["details"], "secondes": c["secondes"], "stats": c["stats"]}
            f.write(json.dumps(ligne, ensure_ascii=False) + "\n")
            f.flush()


def collecter(a: dict) -> Path:
    import multiprocessing as mp
    DONNEES.mkdir(parents=True, exist_ok=True)
    nom = a.get("sortie") or (f"concours-{a['jeu']}-{a['cote']}-c{a['k_compositions']}-e{a['k_effets']}-n{a['k_composes']}"
                              + (f"-l{a['limite']}" if a.get("limite") else "") + ("-sans-connues" if a.get("sans_connues") else "")
                              + ("-strictes" if a.get("compositions_strictes") else ""))
    ctx = mp.get_context("spawn")
    procs, chemins = [], []
    for r in range(a["ouvriers"]):
        ch = str(DONNEES / f"{nom}.part{r}.jsonl")
        chemins.append(ch)
        p = ctx.Process(target=_ouvrier, args=(r, a["ouvriers"], a, ch))
        p.start()
        procs.append(p)
    for p in procs:
        p.join()
    lignes = sorted((json.loads(l) for c in chemins for l in open(c, encoding="utf-8")), key=lambda r: r["id"])
    sortie = DONNEES / f"{nom}.jsonl"
    with sortie.open("w", encoding="utf-8") as f:
        for r in lignes:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    for c in chemins:
        Path(c).unlink()
    return sortie


def relire_regles(chemin: Path, sources: tuple = ("compositions", "effets", "composes"), k: dict | None = None,
                  regles: tuple = REGLES, cote: str | None = None, jeu: str = "mbpp-full") -> dict:
    """Pour chaque règle de `regles`, sur les verts collectés (seulement ceux des `sources` données, et, si `k` = {source: k}, seulement les
    proposés de rang ≤ k dans leur source) : tâches dont le vert rendu est juste au juge strict ; plafond = tâches où un vert juste
    existe ; tâches à vert."""
    lignes = [json.loads(l) for l in open(chemin, encoding="utf-8")]
    if cote:
        # les traits ajoutés après la collecte (relecteur, constantes hors énoncé) : recalculés sur le texte, sans exécution
        from code_sachable.recherche_valeurs import _taches
        taches = {t["id"]: t for t in _taches(jeu, cote, None)}
        for r in lignes:
            t = taches.get(r["id"])
            for x in r.get("details") or []:
                if t is not None and "relecteur" not in x:
                    prog = r["proposes"][x["rang_global"]]["programme"]
                    x["relecteur"] = relecteur(t, prog)
                    x["constantes"] = constantes_hors_enonce(t, prog)
    if k:
        for r in lignes:
            if "erreur" in r:
                continue
            garde = []
            for x in r["details"]:
                p = r["proposes"][x["rang_global"]]
                srcs = [s_ for s_ in p["sources"] if s_ in k]
                # un proposé venu de plusieurs sources : gardé si son rang dans la PREMIÈRE le permet (le rang des autres n'est pas
                # relevé) ; il garde les sources de rang inconnu
                if p["source"] in k and p["rang"] <= k[p["source"]]:
                    garde.append(dict(x, sources=srcs))
            r["details"] = garde
    out = {"tâches": len(lignes), "erreurs": sum(1 for r in lignes if "erreur" in r)}
    plafond, a_vert = 0, 0
    par_regle = Counter()
    gagnes = defaultdict(list)
    for r in lignes:
        if "erreur" in r:
            continue
        tr = [x for x in r["details"] if set(x["sources"]) & set(sources)]
        for x in tr:
            x["sources"] = [s for s in x["sources"] if s in sources]
        if not tr:
            continue
        a_vert += 1
        if any(x.get("juste_strict") for x in tr):
            plafond += 1
        for regle in regles:
            j = departager_traits(tr, regle)
            if j is not None and tr[j].get("juste_strict"):
                par_regle[regle] += 1
                gagnes[regle].append(r["id"])
    out.update({"tâches à vert": a_vert, "plafond": plafond, "justes strict par règle": dict(par_regle)})
    base = set(gagnes["premier"])
    out["par règle : gagnées / perdues contre « premier »"] = {
        rg: (sorted(set(g) - base), sorted(base - set(g))) for rg, g in gagnes.items() if rg != "premier"}
    return out


def combiner(chemin_concours: Path, chemin_recherche: Path, sources: tuple = ("compositions", "effets", "composes"),
             k: dict | None = None, regle: str = REGLE, cote: str | None = None, differer: bool = False, budget: int = 1000) -> dict:
    """Le concours devant la recherche d'I2, RECOMPOSÉ sans relancer la recherche (comme `compositions.combiner`) : si le concours a un vert
    (sources et rangs ≤ k), le vert rendu est son gagnant, au rang = nombre de proposés essayés ; sinon c'est le premier vert de la
    recherche, au rang r + (nombre de proposés). Borne prudente : la recherche relancée sauterait les programmes déjà essayés. Rend les
    justes au juge strict par budget, et les tâches gagnées / perdues contre la recherche seule."""
    from code_sachable.recherche_valeurs import BUDGETS
    lignes = [json.loads(l) for l in open(chemin_concours, encoding="utf-8")]
    if cote:
        from code_sachable.recherche_valeurs import _taches
        taches = {t["id"]: t for t in _taches("mbpp-full", cote, None)}
        for r in lignes:
            t = taches.get(r["id"])
            for x in r.get("details") or []:
                if t is not None and "relecteur" not in x:
                    prog = r["proposes"][x["rang_global"]]["programme"]
                    x["relecteur"] = relecteur(t, prog)
                    x["constantes"] = constantes_hors_enonce(t, prog)
    conc = {r["id"]: r for r in lignes}
    rech = [json.loads(l) for l in open(chemin_recherche, encoding="utf-8")]
    out_l = {}
    for r in rech:
        c = conc.get(r["id"]) or {}
        props = [p for p in c.get("proposes") or [] if p["source"] in sources and (not k or p["rang"] <= k.get(p["source"], 0))]
        n = len(props)
        tr = []
        for x in c.get("details") or []:
            p = c["proposes"][x["rang_global"]]
            if p["source"] in sources and (not k or p["rang"] <= k.get(p["source"], 0)):
                tr.append(dict(x, sources=[s_ for s_ in p["sources"] if s_ in sources]))
        j = departager_traits(tr, regle) if tr else None
        if j is not None and differer and tr[j]["violations"] > 0:
            # le report : la recherche d'abord (budget restant), le gagnant si elle ne trouve rien
            if r.get("resolu") and r["essayes"] + n <= budget:
                out_l[r["id"]] = {"resolu": True, "essayes": r["essayes"] + n, "juste_strict": bool(r.get("juste_strict")),
                                  "par": "recherche", "programme": r.get("programme")}
            else:
                out_l[r["id"]] = {"resolu": True, "essayes": budget, "juste_strict": bool(tr[j].get("juste_strict")),
                                  "par": "concours", "programme": c["proposes"][tr[j]["rang_global"]]["programme"]}
            continue
        if j is not None:
            out_l[r["id"]] = {"resolu": True, "essayes": n, "juste_strict": bool(tr[j].get("juste_strict")), "par": "concours",
                              "programme": c["proposes"][tr[j]["rang_global"]]["programme"]}
        elif r.get("resolu"):
            out_l[r["id"]] = {"resolu": True, "essayes": r["essayes"] + n, "juste_strict": bool(r.get("juste_strict")),
                              "par": "recherche", "programme": r.get("programme")}
        else:
            out_l[r["id"]] = {"resolu": False, "essayes": r["essayes"] + n}
    verts = [x for x in out_l.values() if x["resolu"]]
    base = {x["id"]: x for x in rech}

    def juste(x, b):
        return bool(x.get("resolu") and x.get("juste_strict") and x["essayes"] <= b)

    return {"tâches": len(out_l), "règle": regle, "sources": sources, "k": k,
            "verts par budget": {b: sum(1 for x in verts if x["essayes"] <= b) for b in BUDGETS},
            "justes strict par budget": {b: sum(1 for x in verts if juste(x, b)) for b in BUDGETS},
            "recherche seule : justes strict par budget": {b: sum(1 for x in rech if juste(x, b)) for b in BUDGETS},
            "verts par le concours": sum(1 for x in verts if x["par"] == "concours"),
            "justes par le concours": sum(1 for x in verts if x["par"] == "concours" and x["juste_strict"]),
            "gagnées à 1000": sorted(i for i, x in out_l.items() if juste(x, 1000) and not juste(base[i], 1000)),
            "perdues à 1000": sorted(i for i, x in out_l.items() if juste(base[i], 1000) and not juste(x, 1000))}


def main() -> None:
    import argparse
    p = argparse.ArgumentParser()
    sous = p.add_subparsers(dest="commande", required=True)
    c = sous.add_parser("collecter")
    c.add_argument("--jeu", default="mbpp-full")
    c.add_argument("--cote", default="train")
    c.add_argument("--limite", type=int, default=None)
    c.add_argument("--ids", default=None)
    c.add_argument("--k-compositions", type=int, default=20)
    c.add_argument("--k-effets", type=int, default=10)
    c.add_argument("--k-composes", type=int, default=10)
    c.add_argument("--entrees", type=int, default=ENTREES)
    c.add_argument("--ouvriers", type=int, default=2)
    c.add_argument("--sans-connues", action="store_true", help="sans les compositions connues de MBPP train (pour collecter sur train)")
    c.add_argument("--sortie", default=None)
    c.add_argument("--compositions-strictes", action="store_true", help="les compositions de la passe du 4 novembre (sans `tol`)")
    r = sous.add_parser("regles")
    r.add_argument("chemin")
    r.add_argument("--sources", default="compositions,effets,composes")
    r.add_argument("--k", default=None, help="compositions=5,effets=5,composes=5")
    r.add_argument("--cote", default=None, help="recalculer les traits ajoutés après la collecte (train, validation)")
    cb = sous.add_parser("combiner")
    cb.add_argument("concours")
    cb.add_argument("recherche")
    cb.add_argument("--sources", default="compositions,effets,composes")
    cb.add_argument("--k", default="compositions=5,effets=5,composes=5")
    cb.add_argument("--regle", default=REGLE)
    cb.add_argument("--cote", default=None)
    cb.add_argument("--differer", action="store_true")
    a = vars(p.parse_args())
    if a["commande"] == "combiner":
        k = {x.split("=")[0]: int(x.split("=")[1]) for x in a["k"].split(",")} if a["k"] else None
        print(json.dumps(combiner(Path(a["concours"]), Path(a["recherche"]), tuple(a["sources"].split(",")), k, a["regle"], a["cote"],
                                  a["differer"]), ensure_ascii=False, indent=1))
        return
    if a["commande"] == "collecter":
        a["ids"] = a["ids"].split(",") if a["ids"] else None
        s = collecter(a)
        print(s)
        print(json.dumps(relire_regles(s), ensure_ascii=False, indent=1))
    else:
        k = {x.split("=")[0]: int(x.split("=")[1]) for x in a["k"].split(",")} if a["k"] else None
        print(json.dumps(relire_regles(Path(a["chemin"]), tuple(a["sources"].split(",")), k, cote=a["cote"]), ensure_ascii=False,
                         indent=1))


if __name__ == "__main__":
    main()
