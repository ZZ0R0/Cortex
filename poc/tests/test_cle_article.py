"""La clé d'article (PLAN §8.8, étape 1, 26 octobre 2026) : l'article dont la forme courte est partagée par plusieurs titres du corpus a pour
nœud son titre complet ; la forme courte devient un nœud partagé relié par `alias` à chaque clé ; les lecteurs (couverture, banc, compose)
résolvent la clé complète d'abord et ne traversent pas un lien d'homonyme comme une graphie."""
from __future__ import annotations

import pytest
import takalaya

from cortex.analyse import analyser
from ingestion import entites
from ingestion.entites import CLES_PARTAGEES, cle_d_article, cle_du_sujet, declarer_cles_partagees
from ingestion.vers_takalaya import FAMILLES, Ingestion, operations_a_la_cle
from mesures.couverture import Chemins, Resolveur, cles_du_contexte, est_lien_d_homonyme


@pytest.fixture
def homonymes():
    """Le corpus de deux films « Fame » et d'un « Gas » seul ; vidé après le test (les autres tests tournent sans clé d'article)."""
    declarer_cles_partagees(["Fame (1936 film)", "Fame (2009 film)", "Gas (1981 film)"])
    yield
    CLES_PARTAGEES.clear()


def test_cle_d_article():
    assert cle_d_article("Thomas Jefferson (film)") == "thomas jefferson (film)"
    assert cle_d_article("Princess Elisabeth of Saxe-Altenburg (1826–1896)") == "princess elisabeth of saxe altenburg (1826–1896)"
    assert cle_d_article("Thomas Jefferson") == "thomas jefferson"            # sans parenthèse : la forme du titre
    assert cle_d_article("(Otto)") == entites.forme_du_titre("(Otto)")        # un titre qui n'est qu'une parenthèse garde sa forme


def test_cle_du_sujet_seulement_si_la_forme_est_partagee(homonymes, monkeypatch):
    assert cle_du_sujet("Fame (1936 film)") == "fame (1936 film)"
    assert cle_du_sujet("Gas (1981 film)") == "gas"                            # seul de sa forme : rien à séparer
    monkeypatch.setenv("CORTEX_SANS_CORRECTION", "cle_article")
    assert cle_du_sujet("Fame (1936 film)") == "fame"                          # la mesure témoin


def test_operations_reecrites_sur_la_cle(homonymes):
    ops = [("lien", "fame", "pays", "united kingdom"), ("lien_date", "fame", "publication", "d:1936"),
           ("evenement", "direct", [("agent", "leslie s. hiscott"), ("patient", "fame")], False), ("document",)]
    sortie = operations_a_la_cle(ops, "Fame (1936 film)")
    assert sortie[0] == ("lien", "fame (1936 film)", "pays", "united kingdom")
    assert sortie[1] == ("lien_date", "fame (1936 film)", "publication", "d:1936")
    assert sortie[2] == ("evenement", "direct", [("agent", "leslie s. hiscott"), ("patient", "fame (1936 film)")], False)
    assert sortie[-1] == ("lien", "fame", "alias", "fame (1936 film)")         # le nœud partagé
    assert operations_a_la_cle(ops, "Gas (1981 film)") == ops


def _base_de_deux_films():
    """Deux articles « Fame » ingérés, plus un article qui cite « Fame » sans dire lequel."""
    base = takalaya.Takalaya("en", **FAMILLES)
    ing = Ingestion(base)
    textes = ["Fame is a 1936 British comedy film directed by Leslie S. Hiscott.",
              "Fame is a 2009 American musical film directed by Kevin Tancharoen.",
              "Kevin Tancharoen is an American director. He directed Fame."]
    for mots, titre in zip(analyser(textes), ["Fame (1936 film)", "Fame (2009 film)", "Kevin Tancharoen"]):
        ing.document(mots, titre)
    return base


def test_deux_homonymes_deux_noeuds(homonymes):
    base = _base_de_deux_films()
    a, b, court = base.id("fame (1936 film)"), base.id("fame (2009 film)"), base.id("fame")
    assert a is not None and b is not None and court is not None
    rendus_a = " ".join(base.render(e) for e in base.occurrences_all(a))
    assert "leslie s. hiscott" in rendus_a and "kevin tancharoen" not in rendus_a   # chaque film a son seul réalisateur
    alias = base.vocabulary_id("alias")
    assert base.weight(court, alias, a) and base.weight(court, alias, b)
    assert est_lien_d_homonyme("fame", "fame (1936 film)") and not est_lien_d_homonyme("charles saunders", "charles joel saunders")
    # les lecteurs : la clé d'abord ; le lien d'homonyme n'est pas une graphie (ni pour le résolveur, ni pour les chemins gratuits)
    r = Resolveur(base)
    assert r.resoudre("Fame (1936 film)")[0] == [a]
    assert set(r.resoudre_dans_le_contexte("Fame", ["Fame (2009 film)", "Kevin Tancharoen"])[0]) == {b}
    ch = Chemins(base, 50)
    assert ch.gratuits(a) == {a} and b not in ch.gratuits(court)


def test_cles_du_contexte():
    titres = ["Follow Your Heart (1996 film)", "Follow Your Heart", "Follow Your Heart (1936 film)"]
    question = "Where was the place of death of the director of film Follow Your Heart (1936 Film)?"
    assert cles_du_contexte("Follow Your Heart", titres, question) == ["follow your heart (1936 film)"]
    assert cles_du_contexte("Follow Your Heart", titres) == ["follow your heart", "follow your heart (1996 film)", "follow your heart (1936 film)"]
    # l'entité intermédiaire (le père de « Gerald Drummond (Athlete) ») n'est pas celle que la question cite
    assert cles_du_contexte("Gerald Drummond", ["Gerald Drummond", "Gerald Drummond (athlete)"],
                            "When was Gerald Drummond (Athlete)'s father born?", autre_que_la_question=True) == ["gerald drummond"]
    assert cles_du_contexte("Fast Five", ["Fast Five"]) == []                  # aucun homonyme à parenthèse : la forme courte
    assert cles_du_contexte("Fame (1936 film)", None) == ["fame (1936 film)"]
