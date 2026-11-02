"""C0 de PLAN-CODE-CONTRAINTES : le calque des successions, sur une mini-base écrite par le test.

Deux fichiers de « train » écrits par `connaissance.ingerer.ecrire_base` (comme les vraies bases `code-*.rkyv`), relus par
`arbres.ArbreDeBase` (`node_lines`), comptés par `successions.traiter_base`, rangés dans une base takalaya neuve par `ecrire_calque`, et
relus par `Successions.successeurs`. On vérifie les trois sortes sur des valeurs écrites à la main :
(a) `s.strip().lower()` deux fois, `s.strip().split()` une fois → après `.strip()`, `lower` (2) puis `split` (1) ;
(b) `m = re.match(...)` puis `if m:` puis `m.group(1)` → premier usage `⟨si.condition⟩`, premier attribut `.group` ;
(c) dans le corps d'une fonction : docstring, affectation, `renvoi`, puis `⟨fin⟩` ; le repli d'un contexte inconnu vers la place.
"""

from __future__ import annotations

import pytest

from connaissance.ingerer import ecrire_base

takalaya = pytest.importorskip("takalaya")

A = '''import re


def nettoyer(s):
    """Nettoie."""
    t = s.strip().lower()
    return t


def couper(s):
    return s.strip().split()


def motif(s):
    m = re.match("a(b)", s)
    if m:
        return m.group(1)
    return None
'''
B = '''def bas(s):
    """Bas."""
    t = s.strip().lower()
    return t
'''


@pytest.fixture(scope="module")
def calque(tmp_path_factory):
    from connaissance import successions as S
    dossier = tmp_path_factory.mktemp("succ")
    depot = {"nom": "moi__essai", "modules": "moi__essai", "sources": {"moi__essai/a.py": A, "moi__essai/b.py": B}, "talons": [],
             "meta": {"moi__essai/a.py": {"numero": 1}, "moi__essai/b.py": {"numero": 2}}}
    base = dossier / "code-essai.rkyv"
    ecrire_base("commitpackft", [depot], base, ouvriers=1, journal=lambda s: None)
    bilan = S.traiter_base("essai", dossier, journal=lambda s: None, chemin=base, cotes="train")
    comptes = S.fusionner(dossier, bases=["essai"], journal=lambda s: None)
    S.ecrire_calque(comptes, dossier / "successions.rkyv", journal=lambda s: None)
    return S.Successions(dossier / "successions.rkyv"), comptes, bilan


def test_methode_apres_methode(calque):
    lecteur, comptes, _ = calque
    # ordre 1 : après `.strip()`
    assert lecteur.attestes("a", 1, "strip") == [("lower", 2), ("split", 1)]
    # ordre 2 : (objet `s`, `.strip()`) ; un contexte jamais vu se replie sur l'ordre 1 puis 0
    assert lecteur.successeurs("a", ("s|strip", "strip", "*"), 1) == [("lower", 2, 2)]
    assert [e for e, _, o in lecteur.successeurs("a", ("x|strip", "strip", "*"))] == ["lower", "split"]
    assert lecteur.successeurs("a", ("x|inconnu", "inconnu", "*"), 5)[0][2] == 0


def test_usage_apres_producteur(calque):
    lecteur, _, _ = calque
    assert lecteur.attestes("b", 2, "re.match") == [("⟨si.condition⟩", 1)]
    assert lecteur.attestes("b.", 2, "re.match") == [(".group", 1)]
    assert lecteur.attestes("b", 2, "s.strip().lower") == [("⟨renvoi.valeur⟩", 2)]


def test_instruction_apres_instruction(calque):
    lecteur, _, bilan = calque
    place = "fonction.corps"
    debut = lecteur.attestes("c", 1, f"⟨début⟩|{place}")
    assert debut[0] == ("instruction_expression{valeur:littéral}", 2)
    apres_doc = lecteur.attestes("c", 2, f"⟨début⟩|instruction_expression{{valeur:littéral}}|{place}")
    assert apres_doc == [("affectation{cible:nom,valeur:appel}", 2)]
    assert lecteur.attestes("c", 1, f"renvoi{{valeur:nom}}|{place}") == [("⟨fin⟩", 2)]
    # le corps du `si` : un `renvoi` puis la fin
    assert lecteur.attestes("c", 1, "⟨début⟩|si.corps") == [("renvoi{valeur:appel}", 1)]
    # tout ce qui est compté est relu : chaque contexte du calque rend ses comptes
    assert bilan["événements train"]["a"] == 3 and bilan["événements train"]["b"] == 3


def test_le_calque_relit_les_comptes(calque):
    lecteur, comptes, _ = calque
    for (sorte, ordre, contexte), c in comptes.items():
        assert dict(lecteur.attestes(sorte, ordre, contexte)) == dict(c), (sorte, ordre, contexte)
