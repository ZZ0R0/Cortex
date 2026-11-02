"""P3-c, levier 3 : les mots du message de commit donnés au pilote de trous (`pilote/code_trous_message.py`)."""

from pilote.code_trous_message import (CandidatsDuMessage, appliquer_les_renommages, remplir_les_feuilles_vides,
                                       sorte_de_la_feuille)


def _litteral_str():
    return [{"type": "littéral", "rôle": "argument#2", "attributs": {"sorte": "str"}, "enfants": [],
             "feuilles": [{"clé": "texte", "valeur": None}]}]


def test_la_chaine_du_message_remplit_la_feuille_vide():
    # « Use order in all sponsors view query » : `order_by('packages', 'id')` → `order_by('packages', 'order', 'id')`
    c = CandidatsDuMessage("Use order in all sponsors view query", "x = qs.order_by('packages', 'id')\n")
    assert c.options("chaîne")[0][0] == "'order'"
    sq = _litteral_str()
    assert sorte_de_la_feuille(sq[0], "texte") == "chaîne"
    assert remplir_les_feuilles_vides(sq, c) == 1
    assert sq[0]["feuilles"][0]["valeur"] == "'order'"
    # une feuille déjà écrite n'est pas touchée
    assert remplir_les_feuilles_vides(sq, c) == 0


def test_un_renommage_du_message_remplace_l_ancien_nom():
    c = CandidatsDuMessage("Rename column -> col for consistency with row", "def f(column):\n    return column\n")
    assert ("column", "col") in c.renommages
    sq = [{"type": "nom", "rôle": "valeur", "attributs": {}, "enfants": [], "feuilles": [{"clé": "nom", "valeur": "column"}]}]
    assert appliquer_les_renommages(sq, c) == 1
    assert sq[0]["feuilles"][0]["valeur"] == "col"
    c2 = CandidatsDuMessage("Test the volume rather than series.", "")
    assert ("series", "volume") in c2.renommages


def test_sous_un_attribut_un_nom_neuf_passe_devant_une_classe_du_fichier():
    c = CandidatsDuMessage("Store a timeout value on the TaskWrapper, defaulting to no timeout.", "class TaskWrapper:\n    pass\n")
    assert c.options("nom", "attribut")[0][0] == "timeout"
