"""Tests de I3 (`code_sachable.abstractions`) : forme canonique, anti-unification, écriture en Python vérifiée dans le bac, réécriture
d'une solution, et le calcul du chemin le plus court avec une fonction apprise."""

import ast
import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from code_sachable import abstractions as A  # noqa: E402


def _forme(code: str):
    m = ast.parse(code)
    ctx = A.contexte_du_module(m)
    return A.canoniser(m.body[-1].value, ctx)


def test_anti_unification_a_variables_pres():
    """`sum(x for x in L if x % 2 == 0)` et `sum(v for v in xs if v % 2 == 0)` : un motif à un paramètre (la liste), 6 feuilles fixées ;
    un nom local qui s'écrit pareil dans deux solutions devient un trou (`n * n + 1` et `k * k + 1` → `?0 * ?0 + 1`)."""
    a = _forme("sum(x for x in L if x % 2 == 0)")
    b = _forme("sum(v for v in xs if v % 2 == 0)")
    m = A.anti_unifier(a, b)
    assert m is not None and A.nb_params(m) == 1 and A.feuilles_fixes(m) == 6
    liaison = {}
    assert A.apparier(m, b, liaison) and liaison[0].lab == ("N", "xs", "local")
    assert A.economie(m, b, liaison) == 5
    m2 = A.anti_unifier(_forme("n * n + 1"), _forme("k * k + 1"))
    assert A.nb_params(m2) == 1
    m3 = A.anti_unifier(_forme("n * n + 1"), _forme("n * n + 1"))
    assert A.nb_params(m3) == 1                     # `n` reste un paramètre même identique
    # la variable d'une compréhension ne peut pas devenir un trou : `x * 2` et `x + 1` dans `[… for x in L]`
    assert A.anti_unifier(_forme("[x * 2 for x in L]"), _forme("[x + 1 for x in L]")) is None
    # une écriture n'a pas la forme d'une lecture
    assert _forme("x[0]").lab != A.canoniser(ast.parse("x[0] = 1").body[0].targets[0], A.Contexte()).lab


@pytest.mark.skipif(shutil.which("unshare") is None, reason="le bac demande unshare")
def test_fonction_ecrite_et_reecriture_verifiees_dans_le_bac():
    """Le motif écrit en Python (`def appris_0(p0): return sum(b0 for b0 in p0 if b0 % 2 == 0)`) et une solution réécrite avec lui
    redonnent les mêmes sorties que la solution d'origine, exécutées dans le bac."""
    from code_sachable.bac import Bac
    a = _forme("sum(x for x in L if x % 2 == 0)")
    b = _forme("sum(v for v in xs if v % 2 == 0)")
    m = A.anti_unifier(a, b)
    src, imports = A.source_python("appris_0", m, a)
    assert src.startswith("def appris_0(p0):") and imports == []
    code = "def somme_paire(xs):\n    return sum(v for v in xs if v % 2 == 0)\n"
    sol = A.Solution(0, "t", "mbpp-ref", code, {"setup": ""})
    inst = A.instances(sol)
    us = [x for x in inst if A.apparier(m, x.forme, {})]
    assert len(us) == 1 and us[0].site == "Return.value"
    liaison = {}
    A.apparier(m, us[0].forme, liaison)
    u = A.Usage(0, id(us[0].forme.ast), (), 0, "", tuple(liaison[i].ast for i in sorted(liaison)))
    reecrit = src + "\n" + A.reecrire(sol, [("appris_0", u)])
    assert "return appris_0(xs)" in reecrit
    tests = ["assert somme_paire([1, 2, 3, 4]) == 6", "assert somme_paire([]) == 0", "assert somme_paire([7, -2]) == -2"]
    with Bac() as bac:
        assert [e for e, _ in bac.tester([code, reecrit], tests)] == ["vert", "vert"]


class _Noeud:
    def __init__(self, r_entier, r_etage, enfants=()):
        self.r_entier, self.r_etage, self.enfants = r_entier, r_etage, list(enfants)


def test_chemin_le_plus_court_avec_une_fonction_apprise():
    """Une expression dont le gabarit entier est au rang 150 (hors des 20 premiers) et dont une feuille (un littéral) est au rang 40 :
    sans fonction apprise elle n'est pas exprimable à N = 20 ; une fonction apprise au rang 3 qui fixe ce littéral et laisse un
    paramètre (un nom au rang 1, gabarit `Name` au rang 1) la rend exprimable en 1 + 2 = 3 choix."""
    param = A.Env(_Noeud(1, 1), [("nom lu", 1, "xs", 10)])
    lit = A.Env(_Noeud(1, 1), [("littéral", 40, "'[a-z]+'", 50)])
    racine = A.Env(_Noeud(150, 30, [param, lit]), [])
    assert racine.meilleur(20)[0] is False
    ok, choix, _ = racine.meilleur(None)
    assert ok and choix == 3                         # gabarit entier : 1 + 2 feuilles
    racine2 = A.Env(_Noeud(150, 30, [param, lit]), [])
    racine2.alts.append((3, [param], "appris_0"))
    assert racine2.meilleur(20) == (True, 3, ("appris_0",))
