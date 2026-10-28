"""Vérifie le schéma `schéma:python` (code_python/schema.py) et la vérification des opérations contre lui (code_python/verifier.py)."""
from __future__ import annotations

import ast

from code_python.analyseur import analyser_sources
from code_python.schema import TABLE_AST, Schema, operations_du_schema
from code_python.verifier import verifier_schema


def test_toute_la_syntaxe_de_python_a_un_type():
    """Chaque classe concrète d'instruction, d'expression et de motif d'`ast` (Python 3.13) a son type dans le schéma."""
    concretes = [nom for nom in dir(ast) if not nom.startswith("_") and isinstance(getattr(ast, nom), type)
                 and issubclass(getattr(ast, nom), (ast.stmt, ast.expr, ast.pattern)) and nom not in ("stmt", "expr", "pattern")]
    assert len(concretes) == 63 and [nom for nom in concretes if nom not in TABLE_AST] == []


def test_regles_relues_depuis_les_operations():
    schema = Schema.depuis(operations_du_schema({"argument": 2}))
    assert schema.invisibles == {"classe"} and "compréhension" in schema.portees
    assert schema.accepte_partie("appel", "argument#2") == (True, "")
    assert not schema.accepte_partie("appel", "argument#3")[0]          # rôle de rang non déclaré
    assert not schema.accepte_partie("littéral", "argument#1")[0]
    assert not schema.accepte_partie("appel", "argument")[0]             # ordonné : le rang est obligatoire
    assert schema.vise_bien("si", "corps#1", "renvoi") and not schema.vise_bien("si", "corps#1", "littéral")
    roles = {o["role"]: o for o in operations_du_schema({"argument": 2}) if o["op"] == "declarer_role"}
    assert roles["argument#2"]["base"] == "argument" and roles["argument#2"]["rang"] == 2
    assert roles["appelle"]["sorte"] == "renvoi" and roles["paramètre"]["sorte"] == "structure"


def test_une_ecriture_qui_viole_le_schema_est_refusee():
    operations = analyser_sources({"p/m.py": "def f(a):\n    return len(a)\n"}).operations()
    assert verifier_schema(operations) == []
    litteral = next(o for o in operations if o["op"] == "creer_noeud" and o["type"] == "nom")
    fausses = operations + [{"op": "creer_noeud", "id": 10 ** 6, "calque": litteral["calque"], "type": "littéral",
                             "attributs": {"texte": "1"}, "parties": [["argument#1", litteral["id"]]]}]
    violations = verifier_schema(fausses)
    assert len(violations) == 1 and "non permis sur 'littéral'" in violations[0]
    hors_calque = operations + [{"op": "creer_noeud", "id": 10 ** 6 + 1, "calque": 1, "type": "appel"}]      # 1 = le projet
    assert any("non permis dans un calque 'projet'" in v for v in verifier_schema(hors_calque))


def test_sans_coupure_garde_la_forme_sur_une_ligne():
    """takalaya D131 : un module d'avant D131 refuse `{?≤…}` ; `sans_coupure` rend le gabarit sur une ligne (vers_v3 l'emploie alors)."""
    from code_python.schema import gabarits_du_style, sans_coupure
    assert sans_coupure("f{?≤79+}(a){:}({⇤}{a⇥, }){;}") == "f(a)"
    assert sans_coupure(r"x{?≤}\[{e*, }\]{:}{?≤}\[\n    {e*, }\n\]{:}\[{e¶    ¶,},\n\]{;}{;}y") == r"x\[{e*, }\]y"
    for style in ("unparse", "pep8"):
        assert not any(signe in sans_coupure(g) for g in gabarits_du_style(style).values() for signe in "≤¶⇥⇤")
