"""Tests des tuteurs G3 (code, historique des commits) sur de petits cas fabriqués."""

import ast

from tuteurs import Exemple, couverture
from tuteurs import g3_code_historique as g3

AVANT = '''import os
from setuptools import setup


def lire(d, k):
    try:
        return d[k]
    except:
        pass


class T:
    def test_lire(self):
        self.assertEquals(lire({}, 1), None)


setup(name="x", version="2.3", install_requires=["a"])
'''
APRES = AVANT.replace("assertEquals", "assertEqual").replace('"2.3"', '"2.4"')


def test_unites_et_touchees():
    unites = g3.unites_du_texte(AVANT)
    cles = {u.cle for u in unites}
    assert {"fonction:lire:5", "classe:T:12", "test:T.test_lire:13", "imports", "module:setup:17", "<nouveau>"} <= cles
    assert g3.unites_touchees(AVANT, APRES, unites) == {"test:T.test_lire:13", "module:setup:17"}
    portee = g3.unites_du_texte(AVANT, "portée")
    assert g3.unites_touchees(AVANT, APRES, portee) == {"classe:T:12", "<module>"}


def test_cas11_ou_modifier():
    # comptes fabriqués : les unités de module qui portent un littéral de la forme du message sont touchées
    echantillons = [("Bump version to 2.4", AVANT, {"module:setup:17"})] * 6 + [("Fix lire", AVANT, {"fonction:lire:5"})] * 6
    tables = g3.compter_tables_ou_modifier(echantillons)
    tut = g3.TuteurOuModifier(tables)
    opts = sorted(tut({"message": "Advance version to 2.5", "texte": AVANT}), key=lambda o: -o.score)
    assert opts[0].valeur == "module:setup:17"
    opts = sorted(tut({"message": "Fix lire when the key is missing", "texte": AVANT}), key=lambda o: -o.score)
    assert opts[0].valeur == "fonction:lire:5"


def test_cas11_fichiers_de_la_demande():
    tut = g3.TuteurFichiersDeLaDemande()
    tut.ajouter("Dates : les années", ["poc/ingestion/dates.py", "poc/tests/test_dates.py"])
    tut.ajouter("Dates : les mois", ["poc/ingestion/dates.py"])
    opts = sorted(tut({"message": "Dates : les siècles", "fichiers": ["poc/a.py", "poc/ingestion/dates.py", "poc/z.py"]}),
                  key=lambda o: -o.score)
    assert opts[0].valeur == "poc/ingestion/dates.py"


def test_cas12_co_changements():
    passes = [["poc/x/calc.py", "poc/tests/test_calc.py", "CLAUDE.md"], ["poc/x/calc.py", "poc/tests/test_calc.py"], ["poc/y.py"]]
    tut = g3.TuteurCoChangements(passes)
    fichiers = ["CLAUDE.md", "poc/x/calc.py", "poc/tests/test_calc.py", "poc/y.py"]
    opts = sorted(tut({"ecrit": "poc/x/calc.py", "fichiers": fichiers}), key=lambda o: -o.score)
    assert opts[0].valeur == "poc/tests/test_calc.py"
    assert "poc/x/calc.py" not in {o.valeur for o in opts}
    # la règle de nom source ↔ test, sans aucun historique
    tut = g3.TuteurCoChangements([])
    opts = sorted(tut({"ecrit": "poc/a/dates.py", "fichiers": ["poc/b.py", "poc/tests/test_dates.py"]}), key=lambda o: -o.score)
    assert opts[0].valeur == "poc/tests/test_dates.py"


def test_cas13_et_17_transformations_et_api():
    ta, tb = ast.parse(AVANT), ast.parse(APRES)
    paires = g3.paires_minimales(ta, tb)
    gabarits = [g3.gabarit_de_transformation(x, y) for x, y, _ in paires]
    assert "Attribute(value=@.value,attr='assertEqual')" in gabarits
    # la table : la forme `self.assertEquals` a été vue changée en `self.assertEqual`
    table = {}
    for x, y, _ in paires:
        for cle in g3.cles_de_forme(x):
            table.setdefault(cle, {})
            g = g3.gabarit_de_transformation(x, y)
            table[cle][g] = table[cle].get(g, 0) + 1
    tut = g3.TuteurTransformations(table)
    autre = ast.parse("self.assertEquals(a, b)").body[0].value.func
    opts = sorted(tut({"avant": autre}), key=lambda o: -o.score)
    assert opts[0].valeur == "Attribute(value=@.value,attr='assertEqual')"
    # cas 17
    api = g3.changements_d_api(ta, tb, {}, {}, paires=paires)
    assert ("self.assertEquals", "self.assertEqual") in api
    t17 = {"self.assertEquals": {"self.assertEqual": 3}, ".assertEquals": {"·.assertEqual": 3}}
    tut17 = g3.TuteurApiRemplacante(t17)
    assert tut17({"api": "self.assertEquals"})[0].valeur == "self.assertEqual"
    assert tut17({"api": "cas.assertEquals"})[0].valeur == "cas.assertEqual"


def test_cas14_correction_selon_l_erreur():
    origine = ast.parse("def f(xs, n):\n    total = 0\n    for x in xs:\n        if x < n:\n            total += x\n    return total\n").body[0]
    mutee = ast.parse("def f(xs, n):\n    total = 0\n    for x in xs:\n        if x <= n:\n            total += x\n    return total\n").body[0]
    cands = g3.corrections_candidates(mutee)
    justes = [c for c in cands if ast.dump(g3.appliquer_correction(mutee, c)) == ast.dump(origine)]
    assert len(justes) == 1 and justes[0]["sorte"] == "comparaison"
    sig = g3.signature_d_erreur([{"exception": "AssertionError", "message": "assert 6 == 3", "comparaison": {"op": "=="}}])
    tables = g3.compter_tables_correction([(mutee, sig, [], g3.cle_de_correction(justes[0]), "comparaison")] * 5)
    tut = g3.TuteurCorrectionErreur(tables)
    ex = [Exemple({"definition": mutee, "signature": sig, "lignes_trace": []}, g3.cle_de_correction(justes[0]))]
    assert couverture(tut, ex)["couverture"]["1"] == 1.0
    sig = g3.signature_d_erreur([{"exception": "TypeError", "message": "Index.fichier_de() missing 1 required positional argument: 'noeud'"}])
    assert sig["forme"] == "missing" and sig["manquant"] == "noeud" and sig["appele"] == "fichier_de"


def test_cas40_factorisation():
    texte = '''def main(a, b, out, err):
    x = 1
    print(a)
    out.write(a + "\\n")
    out.flush()
    y = 2
    print(b)
    err.write(b + "\\n")
    err.flush()
    return x + y
'''
    details = []
    opts = g3.tuteur_factorisation({"texte": texte, "details": details})
    assert opts and g3.option_de_factorisation_juste(opts[0].valeur, {"blocs": [(3, 5), (7, 9)]})
    assert details[0][2] == 2          # deux paramètres : le texte écrit, le flux
    avant = "def f():\n    print(1)\n    print(2)\n"
    apres = ("def _p(v):\n    print(v)\n    print(v + 1)\n    print(v * 2)\n\ndef f():\n    _p(1)\n    _p(2)\n")
    assert g3.detecter_factorisation(avant, apres) is None     # les blocs retirés ne ressemblent pas au corps neuf
