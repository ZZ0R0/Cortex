"""L'interface commune des tuteurs (docs/PLAN-TUTEUR.md §7)."""
from tuteurs import Exemple, Option, couverture


def tuteur_jouet(contexte):
    if contexte == "re.match":
        return [Option("groups", 0.07, "comptes"), Option("group", 0.88, "comptes"), Option("end", 0.04, "comptes")]
    return []


def test_couverture_rang_et_taille():
    exemples = [Exemple("re.match", "group"), Exemple("re.match", "end"), Exemple("inconnu", "x")]
    m = couverture(tuteur_jouet, exemples, ks=(1, 5))
    assert m["exemples"] == 3
    assert m["couverture"]["1"] == 1 / 3  # « group » est premier une fois
    assert m["couverture"]["5"] == 2 / 3  # « end » est troisième
    assert m["liste_vide"] == 1 / 3
