"""Vérifie les mesures de la règle de rendu (code_python/rendu_regles.py, takalaya D87 à D91) sur un petit dépôt : le vrai `dates.py`
et un fichier qui a des constructions rares (décorateur, `async`, `match`, `try`/`except*`, f-string collée, `*`/`/` dans les
paramètres) ; chaque fichier écrit par les seules règles a le même arbre `ast` que l'original et le texte d'`ast.unparse` (littéraux de
la source) ; `est_date` reçoit un paramètre et une instruction neuve par les seules écritures de nœuds, le fichier compile, `rewind`
et `fold_into` se comportent comme le décrit D90. Le test se saute si le `.so` V3 manque.
"""
from __future__ import annotations

import pytest

from code_python import vers_v3
from code_python.analyseur import RACINE_POC, analyser_sources
from code_python.rendu_regles import UnparseLitteral, meme_sens, mesurer_la_version_avant_fold, modifier_est_date, reference

TK = vers_v3.charger_takalaya_v3()
pytestmark = pytest.mark.skipif(TK is None, reason=f"{vers_v3.CHEMIN_DU_MODULE_V3} manque")

RARE = (
    "import functools\n"
    "from . import dates as a\n\n\n"
    "@functools.cache\n"
    "async def f(x, /, y: int = 2, *args, z, **kw) -> 'r':\n"
    "    async for i in y:\n"
    "        pass\n"
    "    match x:\n"
    "        case [1, *reste] | {'k': _, **rest}:\n"
    "            return (yield from reste)\n"
    "        case P(a, b=c) if c:\n"
    "            raise ValueError('x') from None\n"
    "    try:\n"
    "        del kw\n"
    "    except* (TypeError, KeyError) as e:\n"
    "        global g\n"
    "    s = ('a'\n"
    "         'b')\n"
    "    t = f'{x!r:>{y}}' 'fin'\n"
    "    return -x ** 2, not (a and b or c), lambda: (q := 1), {*()}, x[1:2, ::3]\n"
)


@pytest.fixture(scope="module")
def petit_depot():
    sources = {"poc/ingestion/dates.py": (RACINE_POC / "ingestion" / "dates.py").read_text(encoding="utf-8"), "poc/ingestion/rare.py": RARE}
    projet = analyser_sources(sources, modules="poc")
    t, _ = vers_v3.construire(TK, {"essai": projet.operations()})
    return t


def test_chaque_fichier_ecrit_par_les_seules_regles_a_le_sens_et_le_texte_d_unparse(petit_depot):
    t = petit_depot
    for fichier in t.fichiers["essai"]:
        original = t.m.source(fichier)
        rendu = t.m.render_rules(fichier)
        assert meme_sens(rendu, original), (t.m.name(fichier), rendu)
        if t.m.name(fichier) == "dates.py":
            assert rendu == reference(original)


def test_la_reference_garde_les_litteraux_de_la_source():
    assert UnparseLitteral("x = \"a\"  +1_0").visit(__import__("ast").parse("x = \"a\"  +1_0")) == 'x = "a" + 1_0'


def test_est_date_par_les_seules_operations(petit_depot, tmp_path):
    t = petit_depot
    avant = mesurer_la_version_avant_fold(t, projet="essai")
    assert avant == {"la version change le texte": True, "rewind_version : fichier identique": True}
    bilan = modifier_est_date(t, None, avec_tests=False, projet="essai")
    assert bilan["règles seules : le paramètre neuf"] == "strict: bool=False"
    assert bilan["règles seules : l'instruction neuve"] == "if strict:\n    assert isinstance(base, str)"
    assert bilan["compile"] is True and bilan["base inchangée pendant la version"]
    assert bilan["lignes changées (diff)"][1:3] == ["-def est_date(base: str) -> bool:", "+def est_date(base: str, strict: bool=False) -> bool:"]
    assert bilan["fold_into : texte de la base = rendu"]
    assert bilan["fold_into : étendues des nœuds neufs"]["appel"] == "isinstance(base, str)"
    assert bilan["retirer les deux ajouts dans une version : fichier d'origine"] and bilan["rewind_version : le texte modifié"]
