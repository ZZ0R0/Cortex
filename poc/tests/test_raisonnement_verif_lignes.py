"""I7 : le prédicteur de valeur intermédiaire et le vérificateur de ligne (`code_sachable/verif_lignes.py`).

Vérifie : le contexte d'une tâche (MBPP 12) ; le repli du prédicteur ; la dernière instruction d'un début ; que le bac vérifiant,
réglages à zéro, refait la recherche d'I2 programme pour programme (même vert, même rang) tout en relevant les lignes ; que la batterie
d'I6 rend « rouge » `sorted(M, key=sorted)` et pas `sorted(M, key=sum)` (MBPP 12)."""

from code_sachable.bac import Bac
from code_sachable.recherche import _taches
from code_sachable.verif_lignes import (REL, Predicteur, brancher, cles_du_pas, contexte, derniere_instruction, observation)


def _tache(cote: str, i: str) -> dict:
    return next(t for t in _taches("mbpp-full", cote, None) if t["id"] == i)


def test_raisonnement_verif_lignes_contexte_et_predicteur():
    c = contexte(_tache("test", "mbpp/12"))
    assert (c["sortie"], c["entree"], c["mot"]) == ("l", "l", "tri")
    assert c["rel"][REL.index("même_contenu_entrée")] == "1" and c["rel"][REL.index("égale_entrée")] == "0"
    P = Predicteur()
    k = cles_du_pas(c, "affecte", 0)
    code_juste = "1111-0-0111000-0-"           # liste égale à la sortie, permutation de l'entrée
    for _ in range(20):
        P.ajouter(k, observation(code_juste, "l"), 1.0)
    autre = cles_du_pas(dict(c, mot="autre"), "affecte", 0)
    pred = P.predire(autre)                     # mot jamais vu : le niveau 1 (sortie, entrée, relation, pas, rang) répond
    assert pred["égale_sortie"][0] > 0.95 and pred["égale_sortie"][2] == 1
    assert pred["sorte_l"][0] > 0.95 and pred["sorte_n"][0] < 0.05


def test_raisonnement_verif_lignes_derniere_instruction():
    assert derniere_instruction("    v1 = sorted(M)\n    v2 = v1[0]\n") == (["v2"], "affecte", 1)
    assert derniere_instruction("    v1 = []\n    for v2 in nums:\n        v1.append(v2)\n") == (["v2", "v1"], "bloc", 1)
    assert derniere_instruction("    return M\n") is None


def test_raisonnement_verif_lignes_eteint_refait_i2():
    from code_sachable.enonce import tuteurs_enonce
    from code_sachable.recherche_valeurs import solveur_valeurs
    t = _tache("validation", "mbpp/551")
    T = tuteurs_enonce()
    with Bac(delai=0.5) as bac:
        r0 = solveur_valeurs(T, 60, 60.0).resoudre(t, bac, t["tests"])
        m = brancher(solveur_valeurs(T, 60, 60.0), mu=0.0, mu_j=0.0, rho=0.0, beta=0.0, lam_r=0.0, coupe=False, verts=False)
        r1 = m.resoudre(t, bac, t["tests"])
    assert r0["resolu"] and (r1["programme"], r1["essayes"]) == (r0["programme"], r0["essayes"])
    assert r1["stats"]["I7 lignes notées"] > 0


def test_raisonnement_verif_lignes_batterie_sur_les_verts():
    from code_sachable.enonce import tuteurs_enonce
    from code_sachable.recherche_valeurs import solveur_valeurs
    t = _tache("test", "mbpp/12")
    m = brancher(solveur_valeurs(tuteurs_enonce(), 10, 10.0))
    m.tache = t
    m._vl_preparer(t, None)
    with Bac(delai=0.5) as bac:
        assert m._vl_violations_du_vert("def sort_matrix(M):\n    return sorted(M, key=sorted)\n", "", bac) > 0
        assert m._vl_violations_du_vert("def sort_matrix(M):\n    return sorted(M, key=sum)\n", "", bac) == 0


def test_raisonnement_verif_lignes_juge_de_ligne():
    from code_sachable.verif_lignes import JugeDeLigne, agreger, traits_du_nom
    assert agreger(["1101", "1001", "1-01"]) == "1-01"
    ts = traits_du_nom("l", "affecte", 0, "1101", "l", False, 0.93)
    assert "so=l" in ts and "p0=1" in ts and "solp0=1" in ts and "acc=9" in ts
    J = JugeDeLigne({"p0=1": 0, "p0=0": 1}, [2.0, -2.0], -1.0, 0.2)
    assert J.predire_traits(ts) > 0.7 > 0.1 > J.predire_traits(traits_du_nom("l", "affecte", 0, "0101", "l", False, None))
