"""Vérifie la portée des nœuds neufs d'une version (code_python/portee_neuve.py, PLAN-AGENT §11.9, takalaya D108) : une variable neuve
est liée et dénotée dans son calque, ses lectures neuves la visent, une lecture existante qu'elle ombre est résolue de nouveau ; un
paramètre neuf est le symbole de ses lectures ; après `fold_into`, la base les résout. Le test se saute si le `.so` V3 manque.
"""
from __future__ import annotations

import pytest

from code_python import vers_v3
from code_python.differences import Executeur, Modification, rejouer
from code_python.portee_neuve import PorteeNeuve

TK = vers_v3.charger_takalaya_v3()
pytestmark = pytest.mark.skipif(TK is None, reason=f"{vers_v3.CHEMIN_DU_MODULE_V3} manque")


def appliquer(avant: str, apres: str):
    m = rejouer(TK, Modification("poc/m.py", avant, apres))
    t, fichier = m.base
    version = t.m.open_version(fichier)
    executeur = Executeur(t, version)
    executeur.appliquer(m.ops)
    assert t.m.render_source(fichier, version) == apres
    return t, fichier, version, executeur


def test_une_variable_neuve_ombre_la_variable_du_fichier():
    avant = "total = 0\n\n\ndef f():\n    return total\n"
    apres = "total = 0\n\n\ndef f():\n    total = 1\n    return total\n"
    t, fichier, v, e = appliquer(avant, apres)
    m = t.m
    f = m.resolve_name("f", fichier)
    du_fichier = m.resolve_name("total", fichier)
    lecture = next(n for n in t.noeuds_du_fichier[fichier] if t.type_de(n) == "nom" and t.attribut(n, "nom") == "total"
                   and t.attribut(n, "contexte") == "lecture")
    assert m.links_in_family(lecture, t.stats, t.role("référence")) == [(du_fichier, 1)]
    bilan = PorteeNeuve(t, v).lier(e.types_neufs)
    assert bilan["liaisons neuves"] == 1 and bilan["occurrences existantes résolues de nouveau (ombre)"] == 1, bilan
    locale = m.version_resolve_name(v, "total", f)
    assert locale is not None and locale != du_fichier
    ecriture = next(n for n, type_ in e.types_neufs.items() if type_ == "nom")
    m.fold_into(v)
    assert m.resolve_name("total", f) == locale and m.resolve_name("total", fichier) == du_fichier
    assert [s for s, c in m.links_in_family(ecriture, t.stats, t.role("référence")) if c > 0] == [locale]
    assert [s for s, c in m.links_in_family(lecture, t.stats, t.role("référence")) if c > 0] == [locale]


def test_un_parametre_neuf_est_le_symbole_de_ses_lectures():
    avant = "def f(a):\n    return a\n"
    apres = "def f(a, b):\n    return a + b\n"
    t, fichier, v, e = appliquer(avant, apres)
    m = t.m
    bilan = PorteeNeuve(t, v).lier(e.types_neufs)
    assert bilan["liaisons neuves"] == 1 and bilan.get("noms neufs non résolus", 0) == 0, bilan
    f = m.resolve_name("f", fichier)
    parametre = m.version_resolve_name(v, "b", f)
    assert e.types_neufs.get(parametre) == "paramètre"
    m.fold_into(v)
    lecture_b = [n for n, type_ in e.types_neufs.items() if type_ == "nom" and t.attribut(n, "nom") == "b"
                 and t.attribut(n, "contexte") == "lecture"]
    assert lecture_b and all([s for s, c in m.links_in_family(n, t.stats, t.role("référence")) if c > 0] == [parametre] for n in lecture_b)


def test_deux_imports_neufs_du_meme_nom():
    """`import logging` puis `import logging.handlers` (neufs tous deux) lient le même nom : le second voit le premier, lié dans le même
    calque à travers la version (le cas qui levait « le nom « logging » désigne déjà … » sur CommitPackFT)."""
    avant = "import log\nimport log.handlers\n\n\ndef f():\n    return log.getLogger('x')\n"
    apres = "import logging\nimport logging.handlers\n\n\ndef f():\n    return logging.getLogger('x')\n"
    t, fichier, v, e = appliquer(avant, apres)
    bilan = PorteeNeuve(t, v).lier(e.types_neufs, e.parents_neufs)
    assert bilan["liaisons neuves"] == 1 and bilan.get("noms neufs non résolus", 0) == 0, bilan
