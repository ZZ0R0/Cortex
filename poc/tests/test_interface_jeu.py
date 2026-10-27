"""Vérifie le filtre de fidélité du jeu « faits → phrase » de l'interface générative (`intellect/interface_jeu.py`) : une phrase couverte
par ses faits est gardée, une phrase qui ajoute un métier, un nom ou une date est écartée ou réduite à ce que ses faits couvrent."""
from __future__ import annotations

from intellect import interface_jeu as J

GENTILES = {"norway": {"norwegian"}, "united states": {"american"}}


def fait(titre, phrase, relation, forme, objet, garde=True, sorte_valeur="e", precision=None, sujet="nom"):
    a = phrase.index(forme)
    d = {"titre": titre, "qid_sujet": "Q1", "paragraphe": 0, "rang_phrase": 0, "phrase": phrase, "relation": relation,
         "objet": objet, "forme": forme, "position": {"debut": a, "fin": a + len(forme)}, "sorte": "sujet", "sorte_valeur": sorte_valeur,
         "sujet_dans_la_phrase": sujet, "garde_par_filtre": garde}
    if precision:
        d["precision_ecrite"] = precision
    return d


MUNTHE = "Adolph Frederik Munthe (12 July 1817 – 7 September 1884) was a Norwegian military officer and government official."


def faits_munthe():
    t = "Adolph Frederik Munthe"
    return [fait(t, MUNTHE, "date of birth", "12 July 1817", {"valeur": "1817-07-12T00:00:00Z"}, sorte_valeur="t", precision="jour"),
            fait(t, MUNTHE, "date of death", "7 September 1884", {"valeur": "1884-09-07T00:00:00Z"}, sorte_valeur="t", precision="jour"),
            fait(t, MUNTHE, "country of citizenship", "Norwegian", {"qid": "Q20", "libelle": "Norway"}),
            fait(t, MUNTHE, "occupation", "military officer", {"qid": "Q189290", "libelle": "military officer"})]


def test_munthe_reduite_au_couvert():
    v = J.juger_phrase(faits_munthe(), GENTILES)
    assert v["garde"]
    assert v["phrase"] == "Adolph Frederik Munthe (12 July 1817 – 7 September 1884) was a Norwegian military officer."
    assert ("Adolph Frederik Munthe", "country of citizenship", "Norway") in v["faits"]
    assert ("Adolph Frederik Munthe", "date of birth", "1817-07-12") in v["faits"]


def test_nom_propre_hors_des_faits_ecarte():
    p = "Kátia Lund (born March 13, 1966 in Rio de Janeiro) is a film director."
    f = [fait("Kátia Lund", p, "date of birth", "March 13, 1966", {"valeur": "1966-03-13T00:00:00Z"}, sorte_valeur="t", precision="jour"),
         fait("Kátia Lund", p, "occupation", "film director", {"qid": "Q2526255", "libelle": "film director"})]
    v = J.juger_phrase(f, GENTILES)
    assert not v["garde"] and v["raison"] == "nom propre hors des faits"


def test_date_ecrite_plus_precise_que_wikidata():
    # Wikidata écrit 1901 « 1901-01-01 » ; la phrase dit « 31 December 1901 » : l'entrée prend la date écrite
    p = "Giuseppe Serembe (6 March 1844 – 31 December 1901) was an poet."
    f = fait("Giuseppe Serembe", p, "date of death", "31 December 1901", {"valeur": "1901-01-01T00:00:00Z"}, sorte_valeur="t",
             precision="jour")
    assert J.date_ecrite(f) == "1901-12-31"
    deux = fait("X", "X (1895–1972) was a poet.", "date of birth", "1895–1972", {"valeur": "1895-01-01T00:00:00Z"}, sorte_valeur="t")
    assert J.date_ecrite(deux) is None          # deux années : la seconde ne serait couverte par rien


def test_parenthese_sans_couvert_retiree_et_sorte_realignee():
    p = "Respect (Regwoupman Sitwayen Pou Espwa) is a political party in Haiti."
    f = [fait("Respect", p, "country", "Haiti", {"qid": "Q790", "libelle": "Haiti"})]
    v = J.juger_phrase(f, GENTILES, sortes=[("instance of", "political party", {"political party"})])
    assert v["garde"] and v["phrase"] == "Respect is a political party in Haiti."
    assert ("Respect", "instance of", "political party") in v["faits"]


def test_mot_de_relation_admis_seulement_avec_sa_relation():
    p = "He was born in Bilbao."
    avec = [fait("Juan de Barroeta", p, "place of birth", "Bilbao", {"qid": "Q8692", "libelle": "Bilbao"}, sujet="pronom")]
    assert J.juger_phrase(avec, GENTILES)["garde"]
    assert J.juger_phrase(avec, GENTILES)["mention"] == "he"
    sans = [fait("Juan de Barroeta", p, "place of death", "Bilbao", {"qid": "Q8692", "libelle": "Bilbao"}, sujet="pronom")]
    assert J.juger_phrase(sans, GENTILES)["raison"] == "mot hors de la liste"


def test_entree_et_valeur():
    assert J.entree_des_faits([("Ruth", "instance of", "impact crater")]) == "<m> nom <f> Ruth <r> instance of <o> impact crater"
    f = fait("X", "X was born in Kristiania.", "place of birth", "Kristiania", {"qid": "Q1", "libelle": "Christiania"})
    assert J.valeur_de_l_objet(f, GENTILES) == "Kristiania"      # la forme ne se déduit pas du libellé : on garde la forme
    assert J.nom_du_sujet("The Underground Man (novel)") == "The Underground Man"


# ── les règles de la v2 (27 octobre 2026) ──
class FauxWikidata:
    """La base Wikidata réduite à l'inclusion d'Aarhus (Q25319) au Danemark (Q35)."""
    def inclusion(self, qa, qb):
        return "country" if (qa, qb) == ("Q25319", "Q35") else None


def faits_stroustrup(phrase):
    t = "Bjarne Stroustrup"
    return [fait(t, phrase, "place of birth", "Aarhus", {"qid": "Q25319", "libelle": "Aarhus"}),
            fait(t, phrase, "country of citizenship", "Denmark", {"qid": "Q35", "libelle": "Denmark"})]


def test_juxtaposition_realignee_ou_ecartee():
    p = "Bjarne Stroustrup was born in Aarhus, Denmark."
    v = J.juger_phrase(faits_stroustrup(p), GENTILES, wikidata=FauxWikidata())
    assert v["garde"] and ("Aarhus", "country", "Denmark") in v["faits"]
    assert J.juger_phrase(faits_stroustrup(p), GENTILES)["raison"] == "juxtaposition"      # sans la base : écartée


def test_mention_courte_et_mot_manquant():
    def naissance(phrase):
        return [fait("Bjarne Stroustrup", phrase, "place of birth", "Aarhus", {"qid": "Q25319", "libelle": "Aarhus"})]
    v = J.juger_phrase(naissance("Stroustrup was born in Aarhus."), GENTILES)
    assert v["garde"] and v["mention"] == "court"
    assert J.juger_phrase(naissance("Bjarne Stroustrup was born in Aarhus."), GENTILES)["mention"] == "nom"
    q = "At the , Wamboin had a population of 1805."
    f = [fait("Wamboin", q, "population", "1805", {"valeur": "1805"}, sorte_valeur="q")]
    assert J.juger_phrase(f, GENTILES)["raison"] == "mot manquant"
