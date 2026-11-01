"""Les éditions du témoin (`temoin/editions.py`) : référence exacte, application, ancrage, morceaux, unités."""

import random

from temoin.editions import (appliquer, arbre, chercher, decouper, editions_de_reference, plages_de_reference, unites,
                             unites_changees)


def test_chercher_debut_de_ligne():
    assert chercher("x\nax\nx\n", "x\n", 1) == 5
    assert chercher("a\nb", "b", 0) == 2
    assert chercher("a\nbc", "b", 0) == -1


def test_decouper():
    assert decouper([300, 300, 100], 512) == [(0, 1), (1, 3)]
    assert decouper([], 512) == [(0, 0)]
    assert decouper([900], 512) == [(0, 1)]


def test_insertion_ancree_et_lignes_vides_ambigues():
    avant = "def f():\n    return 1\n\n\ndef g():\n    return 2\n\n\nx = 1\n"
    apres = "def f():\n    return 1\n\n\ndef g():\n    return 2\n\n\ndef h():\n    pass\n\n\nx = 1\n"
    ref = editions_de_reference(avant, apres, [(0, 9)])
    assert ref.exacte
    (ancien, nouveau), = ref.par_morceau[0]
    assert ancien.strip() and chercher(avant, ancien, 0) >= 0


def test_reference_exacte_sur_textes_au_hasard():
    hasard = random.Random(3)
    vocabulaire = ["a\n", "b\n", "\n", "c = 1\n", "    pass\n", "def f():\n"]
    for _ in range(300):
        avant = "".join(hasard.choice(vocabulaire) for _ in range(hasard.randint(0, 30)))
        apres_l = [l for l in avant.splitlines(keepends=True) if hasard.random() > 0.2]
        for _ in range(hasard.randint(0, 3)):
            apres_l.insert(hasard.randint(0, len(apres_l)), hasard.choice(vocabulaire + ["z\n"]))
        apres = "".join(apres_l)
        n = len(avant.splitlines())
        coupe = hasard.randint(0, n)
        morceaux = [(0, coupe), (coupe, n)] if 0 < coupe < n else [(0, n)]
        ref = editions_de_reference(avant, apres, morceaux)
        if ref.irrepresentables == 0:
            assert ref.exacte, (avant, apres)
            assert appliquer(avant, morceaux, ref.par_morceau)[0] == apres


def test_application_introuvable_et_chevauchement():
    avant = "a\nb\nc\n"
    texte, bilan = appliquer(avant, [(0, 2), (2, 3)], [[("b\n", "B\n"), ("zz\n", "y\n")], [("b\nc\n", "X\n")]])
    assert texte == "a\nB\nc\n"
    assert (bilan.appliquees, bilan.introuvables, bilan.chevauchees) == (1, 2, 0)   # le 2e morceau cherche depuis sa ligne 2 : « b » est avant
    texte, bilan = appliquer(avant, [(0, 3), (0, 3)], [[("a\nb\n", "A\n")], [("b\n", "Q\n")]])
    assert texte == "A\nc\n" and bilan.chevauchees == 1


def test_unites_et_arbre():
    texte = "x = 1\nclass A:\n    def f(self):\n        pass\n"
    assert unites(texte) == ["module", "A", "A.f", "A.f"]
    apres = texte.replace("pass", "return 2")
    assert unites_changees(texte, plages_de_reference(texte, apres)) == {"A.f"}
    assert arbre("x = 1  # commentaire\n") == arbre("x = 1\n")
    assert arbre("def (:\n") is None
