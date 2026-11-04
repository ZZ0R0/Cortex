"""Lot 3 de PLAN-RAISONNEMENT, point 2 : les EXEMPLES écrits dans l'énoncé, lus à part du reste de l'énoncé.

À quoi ça sert. Une tâche de HumanEval écrit ses exemples dans sa docstring, donc dans l'énoncé : HumanEval 45 (« Given length of a side
and high return area for a triangle. ») porte, à la fin de son énoncé, `>>> triangle_area(5, 3)` puis `7.5`. Pour le lot 2, tout nombre de
l'énoncé est une « constante de l'énoncé » : les compositions d'I5 ajoutent 7.5 à leurs constantes (`compositions.constantes_de_l_enonce`)
et proposent `max(7.5, a - h)` (vert sur l'unique exemple, faux) ; les deux filtres qui écartent une constante recopiée des tests
(« littéral des tests absent de l'énoncé », « constantes hors énoncé ») ne l'écartent pas, puisque 7.5 est écrit dans l'énoncé. Sur MBPP
les tests sont à part et ce cas n'existe pas. Ici, un littéral d'EXEMPLE n'est plus un littéral de l'énoncé.

Définitions, sur des cas réels.
- **Un exemple de l'énoncé** : une ligne `>>> appel` suivie de la sortie (HumanEval 2 : `>>> truncate_number(3.5)` / `0.5`), ou une ligne
  qui écrit un appel de la fonction suivi d'une flèche ou d'un égal (`f(3) ➞ 9`, `f(3) == 9`, `f(3) => 9`, `f(3) -> 9`).
- **L'énoncé sans exemples** (`enonce_sans_exemples`) : l'énoncé dont ces lignes (et les titres « Example: », « For example: ») sont
  retirées. HumanEval 45 → « Given length of a side and high return area for a triangle. » ; un énoncé de MBPP est rendu tel quel.
- **Les assertions des exemples** (`assertions_des_exemples`) : chaque exemple écrit en `assert appel == sortie` ; elles s'ajoutent aux
  assertions visibles (`vue_du_concours`) quand elles n'y sont pas déjà (les 70 tâches de HumanEval du protocole A les ont déjà, lues
  par `taches.charger_humaneval` pour la seule forme `>>>`).
- **Une tâche à un exemple** (`tache_a_un_exemple`, pour IMITER HumanEval sur des tâches d'entraînement) : la première assertion visible
  seulement, écrite aussi à la fin de l'énoncé en `>>> appel` / sortie ; les deux autres passent en assertions cachées (le juge seul les
  lit). MBPP 17 (« Write a function to find the perimeter of a square. ») → énoncé « Write a function to find the perimeter of a
  square.\\n>>> square_perimeter(10)\\n40 », tests `["assert square_perimeter(10) == 40"]`.

INTERFACE :
- `enonce_sans_exemples(enonce, entree=None) -> str`
- `litteraux_des_exemples(tache) -> set[str]` : les littéraux (repr) des assertions visibles et des exemples de l'énoncé.
- `assertions_des_exemples(tache) -> list[str]`
- `vue_du_concours(tache) -> dict` : la tâche telle que le concours la lit avec l'option `exemples_a_part` (énoncé sans exemples,
  assertions visibles + assertions des exemples, `enonce_complet` gardé, `litteraux_exemples`).
- `tache_a_un_exemple(tache) -> dict | None`
Option qui l'active : `concours.concourir(…, exemples_a_part=True)` ; `systeme.py lancer --exemples-a-part`.
"""

from __future__ import annotations

import ast
import re

_TITRES = re.compile(r"^\s*(for\s+)?(examples?|e\.g\.|for instance|samples?)\s*[:.]?\s*$", re.I)
_FLECHE = re.compile(r"\s*(==>|=>|->|➞|→|==|should return|returns|gives)\s*")


def _est_appel_de(texte: str, entree: str | None) -> bool:
    try:
        n = ast.parse(texte.strip(), mode="eval").body
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return False
    return isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and (entree is None or n.func.id == entree)


def _couples_des_lignes(enonce: str, entree: str | None) -> tuple[list[tuple[str, str]], set[int]]:
    """Les exemples (appel, sortie) de l'énoncé et les indices des lignes qui les portent (lignes à retirer)."""
    lignes = (enonce or "").splitlines()
    couples, retirees = [], set()
    i = 0
    while i < len(lignes):
        s = lignes[i].strip()
        if s.startswith(">>>"):
            retirees.add(i)
            appel = s[3:].strip()
            j = i + 1
            sortie = []
            while j < len(lignes) and lignes[j].strip() and not lignes[j].strip().startswith(">>>"):
                sortie.append(lignes[j].strip())
                retirees.add(j)
                j += 1
            if sortie and _est_appel_de(appel, entree):
                couples.append((appel, " ".join(sortie)))
            i = j
            continue
        if entree and (entree + "(") in s:
            # `f(3) ➞ 9`, `f([1, 2]) == 3` : l'appel est la tête qui se lit comme un appel de la fonction
            k = s.find(entree + "(")
            reste = s[k:]
            for m in _FLECHE.finditer(reste):
                gauche, droite = reste[:m.start()], reste[m.end():].strip().rstrip(".;,")
                if _est_appel_de(gauche, entree) and droite:
                    couples.append((gauche.strip(), droite))
                    break
            retirees.add(i)
        elif _TITRES.match(s):
            retirees.add(i)
        i += 1
    return couples, retirees


def enonce_sans_exemples(enonce: str, entree: str | None = None) -> str:
    """L'énoncé sans ses lignes d'exemple (voir l'en-tête). HumanEval 2 : « … Return the decimal part of the number. » (les lignes
    `>>> truncate_number(3.5)` et `0.5` retirées)."""
    if not enonce or (">>>" not in enonce and not (entree and entree + "(" in enonce)):
        return enonce or ""
    _, retirees = _couples_des_lignes(enonce, entree)
    lignes = [l for i, l in enumerate(enonce.splitlines()) if i not in retirees]
    return "\n".join(lignes).strip()


def assertions_des_exemples(tache: dict) -> list[str]:
    """Les exemples de l'énoncé écrits en assertions (sortie lisible comme littéral Python seulement) : HumanEval 45 →
    `["assert triangle_area(5, 3) == 7.5"]`."""
    couples, _ = _couples_des_lignes(tache.get("enonce") or "", tache.get("entree"))
    out = []
    for appel, sortie in couples:
        try:
            v = ast.literal_eval(sortie)
        except (ValueError, SyntaxError, TypeError, MemoryError, RecursionError):
            continue
        out.append(f"assert {appel} == {v!r}")
    return out


def _cle_d_assertion(texte: str) -> str | None:
    try:
        n = ast.parse(texte)
    except SyntaxError:
        return None
    t = n.body[0].test if n.body and isinstance(n.body[0], ast.Assert) else None
    if isinstance(t, ast.Compare) and len(t.ops) == 1:
        try:
            return ast.dump(t.left) + "|" + repr(ast.literal_eval(t.comparators[0]))
        except (ValueError, SyntaxError, TypeError, MemoryError, RecursionError):
            return ast.dump(t)
    return ast.dump(n)


def litteraux_des_exemples(tache: dict) -> set[str]:
    """Les littéraux (repr) des assertions visibles et des exemples de l'énoncé (hors booléens et None) : HumanEval 45 → {'5', '3',
    '7.5'}."""
    vus = set()
    for texte in list(tache.get("tests") or []) + assertions_des_exemples(tache):
        try:
            arbre = ast.parse(texte)
        except SyntaxError:
            continue
        for n in ast.walk(arbre):
            if isinstance(n, ast.Constant) and not isinstance(n.value, bool) and n.value is not None:
                vus.add(repr(n.value))
            elif isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub) and isinstance(n.operand, ast.Constant) \
                    and isinstance(n.operand.value, (int, float)) and not isinstance(n.operand.value, bool):
                vus.add(repr(-n.operand.value))
    return vus


def vue_du_concours(tache: dict) -> dict:
    """La tâche lue par le concours avec `exemples_a_part` : énoncé sans exemples ; assertions visibles complétées par celles des
    exemples ; l'énoncé complet gardé dans `enonce_complet`, les littéraux d'exemple dans `litteraux_exemples`. Une tâche sans exemple
    dans l'énoncé (MBPP) est rendue avec le même énoncé et les mêmes tests."""
    if tache.get("enonce_complet") is not None:
        return tache                                      # déjà une vue
    tests = list(tache.get("tests") or [])
    cles = {_cle_d_assertion(t) for t in tests}
    for a in assertions_des_exemples(tache):
        if _cle_d_assertion(a) not in cles:
            tests.append(a)
            cles.add(_cle_d_assertion(a))
    v = dict(tache, enonce=enonce_sans_exemples(tache.get("enonce") or "", tache.get("entree")), tests=tests,
             enonce_complet=tache.get("enonce") or "")
    v["litteraux_exemples"] = sorted(litteraux_des_exemples(v))
    return v


def tache_a_un_exemple(tache: dict) -> dict | None:
    """La tâche réduite à sa première assertion visible, écrite aussi dans l'énoncé à la manière de HumanEval (voir l'en-tête) ; None si
    cette assertion n'est pas de la forme `assert f(…) == littéral`."""
    from code_sachable.recherche_valeurs import lire_but
    tests = list(tache.get("tests") or [])
    if not tests:
        return None
    premiere = dict(tache, tests=tests[:1])
    try:
        but = lire_but(premiere)
    except Exception:  # noqa: BLE001
        return None
    if not but["entrees"] or but["attendus"][0] is None:
        return None
    try:
        args = ast.literal_eval(but["entrees"][0])
        sortie = ast.literal_eval(but["attendus"][0])
    except (ValueError, SyntaxError, TypeError, MemoryError, RecursionError):
        return None
    if not isinstance(args, tuple):
        args = (args,)
    appel = f"{tache['entree']}({', '.join(repr(a) for a in args)})"
    enonce = (tache.get("enonce") or "").rstrip() + f"\n>>> {appel}\n{sortie!r}"
    return dict(tache, enonce=enonce, tests=[f"assert {appel} == {sortie!r}"],
                tests_caches=tests[1:] + list(tache.get("tests_caches") or []), un_exemple=True)
