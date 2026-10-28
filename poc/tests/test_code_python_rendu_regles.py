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
from collections import Counter

from code_python.rendu_regles import UnparseLitteral, lignes_differentes, meme_sens, mesurer_la_version_avant_fold, modifier_est_date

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


def test_chaque_fichier_ecrit_par_les_seules_regles_a_le_sens_de_l_original_et_ses_commentaires(petit_depot):
    """Le sens (même arbre `ast`) ; et, depuis PLAN-AGENT §11.7, les commentaires et les lignes vides de `dates.py` sont tous écrits par
    les règles : les seules lignes perdues sont des lignes de code mises en forme autrement (coupures, parenthèses)."""
    t = petit_depot
    for fichier in t.fichiers["essai"]:
        original = t.m.source(fichier)
        rendu = t.m.render_rules(fichier)
        assert meme_sens(rendu, original), (t.m.name(fichier), rendu)
        if t.m.name(fichier) == "dates.py":
            perdues, total, sortes = lignes_differentes(rendu, original)
            assert sortes["vide"] == 0 and sortes["commentaire seul"] == 0, sortes
            assert set(sortes) <= {"coupée", "autre"} and perdues < total // 5, (perdues, total, sortes)


# un fichier dont chaque commentaire et chaque ligne vide est un nœud de bloc : écrit par les seules règles, il redonne l'original
MISE_EN_FORME = (
    "\n"
    "  \n"
    "#!/usr/bin/env python\n"
    "\"\"\"Le module.\"\"\"\n"
    "# en-tête\n"
    "\n"
    "import os  # le système\n"
    "\n"
    "\n"
    "def f(a):  # la fonction\n"
    "    x = 1   # trois espaces\n"
    "  # décalé\n"
    "    \n"
    "    if x:\n"
    "        pass\n"
    "    # avant else\n"
    "    else:\n"
    "        y = 2\n"
    "# colonne zéro\n"
    "    return y\n"
    "    # après la dernière instruction\n"
    "x = 4\n"
    "class C:\n"
    "    def m(self):\n"
    "        return 1\n"
    "    def n(self):\n"
    "        return 2\n"
    "# fin"
)


def test_un_fichier_de_commentaires_et_de_lignes_vides_s_ecrit_par_les_seules_regles():
    projet = analyser_sources({"poc/m.py": MISE_EN_FORME}, modules="poc")
    t, _ = vers_v3.construire(TK, {"essai": projet.operations()})
    fichier = t.fichiers["essai"][0] if isinstance(t.fichiers["essai"], list) else next(iter(t.fichiers["essai"]))
    assert t.m.render_rules(fichier) == MISE_EN_FORME
    types = Counter(n.type for n in projet.noeuds.values())
    assert types["commentaire"] == 7 and types["commentaire_de_fin"] == 3, types
    # 2 au début du fichier (dont une qui porte des blancs), 1 après l'en-tête, 2 avant f (le style unparse en met 1), 1 qui porte des
    # blancs ; « aucune » (lignes: 0) avant `class` et `n`
    assert sorted(n.attributs["lignes"] for n in projet.noeuds.values() if n.type == "ligne_vide") == [0, 0, 1, 1, 2, 2]   # 2 au début


# PLAN-AGENT §11.11 : chaque f-string s'écrit exactement par ses seules règles (morceaux bruts, accolades, guillemets, `!r`, `:format`,
# `=`, blancs et parenthèses dans les accolades, imbrications, chaînes collées, une première chaîne qui n'est pas une f-string)
FSTRINGS = (
    "a = f\"v{b!r}\" + f'{x!r:>{w}.{p}f} {y=}' + f\"{x = }\" + f\"{x=:>10}\"\n"
    "b = f\"a{x}b\" \"c\" + f\"{x}\" f\"{y}\" + \"a {\" f\"{b}\" + f\"{a}\" 'b'\n"
    "c = (f\"Not deleting {m} because \"\n"
    "     f\"measure {p}\")\n"
    "d = f\"{ (a if b else c) !r}\" + f'{a if b else c}' + f\"{f'{a}'}\" + f'{ {1: 2} }' + f'{(lambda: 1)()}'\n"
    "e = rf'\\d{x}' + f\"\"\"a\n{x}\n\"\"\" + f'{x:{w}{p}}' + f\"{{échappée}} {x}\"\n"
)


def test_chaque_f_string_s_ecrit_exactement_par_ses_seules_regles():
    projet = analyser_sources({"poc/m.py": FSTRINGS}, modules="poc")
    t, _ = vers_v3.construire(TK, {"essai": projet.operations()})
    fichier = t.fichiers["essai"][0] if isinstance(t.fichiers["essai"], list) else next(iter(t.fichiers["essai"]))
    assert t.m.render_rules(fichier) == FSTRINGS
    assert sum(1 for n in projet.noeuds.values() if n.type == "chaîne_formatée") >= 20   # les spécifications de format comprises


# PLAN-AGENT §11.12 (takalaya D127) : un appel qui dépasse la largeur (style `unparse` : la plus longue ligne du fichier, au moins 79)
# est coupé par sa règle, ses arguments continués sous le premier — la forme du code de poc/ (914 appels coupés sur 976)
COUPEE = ("resultat = calculer_la_chose(premier_argument_long, second_argument_long, troisieme,\n"
          "                             quatrieme_argument, cle=valeur_par_defaut)\n"
          "def f(premier_parametre_du_monde, second_parametre_du_monde, troisieme_parametre):\n    return 1\n")


def test_un_appel_trop_large_est_coupe_par_sa_regle():
    projet = analyser_sources({"poc/m.py": COUPEE}, modules="poc")
    t, _ = vers_v3.construire(TK, {"essai": projet.operations()})
    fichier = t.fichiers["essai"][0] if isinstance(t.fichiers["essai"], list) else next(iter(t.fichiers["essai"]))
    assert t.m.render_rules(fichier) == COUPEE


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
