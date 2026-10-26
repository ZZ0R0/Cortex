"""Tests de l'avant-goût du jeu V2 : le tirage stable des articles de la source `wikidata-test` (jeux/wikidata_source_test.py) et la
mise en question d'un fait aligné pour le banc (mesures/banc_wikidata.py).

Cas : le tirage ne dépend que des titres (même résultat quel que soit l'ordre) ; un fait à objet élément est cherché sous son libellé
Wikidata, un fait daté sous sa forme écrite ; la question porte le paragraphe découpé en phrases et le triplet.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from jeux.wikidata_source_test import choisir_articles  # noqa: E402
from mesures.banc_wikidata import objet_ecrit, question_du_fait  # noqa: E402


def test_tirage_stable():
    a = choisir_articles({"A": [], "B": [], "C": [], "D": []}, 2)
    b = choisir_articles({"D": [], "C": [], "B": [], "A": []}, 2)
    assert a == b and len(a) == 2


def test_question_du_fait():
    fait = {"titre": "Theron Strinden", "relation": "sibling", "objet": {"qid": "Q5326", "libelle": "Earl Strinden"},
            "forme": "Earl Strinden", "paragraphe": 0}
    q, sq = question_du_fait(fait, "Theron Strinden was a politician. His younger brother Earl Strinden served in the House.")
    assert q["context"] == [["Theron Strinden", ["Theron Strinden was a politician.", "His younger brother Earl Strinden served in the House."]]]
    assert sq["triplet"] == ("Theron Strinden", "sibling", "Earl Strinden")
    assert objet_ecrit({"objet": {"valeur": "1919-05-26T00:00:00Z"}, "forme": "May 26, 1919"}) == "May 26, 1919"
    assert objet_ecrit({"objet": {"qid": "Q270", "libelle": "Warsaw"}, "forme": "Warszawa"}) == "Warsaw"
