"""P3-c, leviers 2 et 1 : les traits des candidats de forme et le tirage du volume (`pilote/code_trous_traits.py`)."""

from pilote.code_trous_formes import FormesDuFichier
from pilote.code_trous_traits import contexte_c0, forme_courte_arbre, forme_courte_squelette, seau_log

TEXTE = "def f(y):\n    x = g(y)\n    if x:\n        return x\n    return None\n"


def _formes(texte: str) -> FormesDuFichier:
    """Un `FormesDuFichier` construit sur un texte (sans base) : l'arbre de l'analyseur et le rôle de chaque nœud."""
    from trous.generer import arbre_du_texte
    ff = FormesDuFichier.__new__(FormesDuFichier)
    ff.arbre = arbre_du_texte("essai/m.py", texte)
    ff.role_de = {e: r for x in ff.arbre.prefixe for r, e in ff.arbre.noeuds[x].parties}
    return ff


def test_seau_log():
    assert [seau_log(n) for n in (0, 1, 2, 3, 4, 7, 8, 10**9)] == [0, 1, 2, 2, 3, 3, 4, 15]


def test_la_forme_courte_est_la_meme_sur_l_arbre_et_sur_le_squelette():
    ff = _formes(TEXTE)
    N = ff.arbre.noeuds
    affectation = next(x for x in ff.arbre.prefixe if N[x].type == "affectation")
    assert forme_courte_arbre(N, affectation) == "affectation{cible:nom,valeur:appel}"
    sq = ff.squelette(affectation, ff.role_de[affectation])
    assert forme_courte_squelette(sq) == forme_courte_arbre(N, affectation)


def test_le_contexte_c0_d_une_instruction_est_l_instruction_d_avant():
    ff = _formes(TEXTE)
    N = ff.arbre.noeuds
    si = next(x for x in ff.arbre.prefixe if N[x].type == "si")
    ordre2, ordre1 = contexte_c0(ff, si, ff.role_de[si], N[N[si].parent].type)
    assert ordre1 == "affectation{cible:nom,valeur:appel}|fonction.corps"
    assert ordre2.startswith("⟨début⟩|affectation")
    # un trou qui n'est pas dans un bloc n'a pas de contexte
    appel = next(x for x in ff.arbre.prefixe if N[x].type == "appel")
    assert contexte_c0(ff, appel, ff.role_de[appel], "affectation") is None
