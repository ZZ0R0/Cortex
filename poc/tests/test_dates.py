"""Vérifie les dates (ingestion/dates.py) : détection, attribution, quantités takalaya, résolution dans la mesure."""
from __future__ import annotations

import takalaya

from cortex.analyse import analyser
from ingestion.dates import analyser_date_texte, detecter_dates, regles_dates
from ingestion.entites import fusionner_noms_propres, fusionner_titre, ramener_pronoms
from ingestion.vers_takalaya import FAMILLES, Ingestion
from mesures.couverture import Resolveur


def test_analyse_texte():
    assert analyser_date_texte("December 6, 1899") == "d:1899-12-06"
    assert analyser_date_texte("28 August 1921") == "d:1921-08-28"
    assert analyser_date_texte("June 1980") == "d:1980-06-00"
    assert analyser_date_texte("2003") == "d:2003-00-00"
    assert analyser_date_texte("1882-04-17") == "d:1882-04-17"
    assert analyser_date_texte("Christopher Nolan") is None
    from ingestion.dates import est_annee
    assert not est_annee("፩፱፱፱") and not est_annee("1899x") and est_annee("1899")   # chiffres ASCII seulement


def test_regles_sur_phrases():
    phrases = ["James Searle Dawley (May 13, 1877 – March 30, 1949) was an American producer.",
               "Xawery Żuławski (born 22 December 1971 in Warsaw) is a Polish film director.",
               "Blind Shaft is a 2003 film about a pair of brutal con artists.",
               "The film was released on 12 June 1980 and he died in 1994.",
               "In 1995 he graduated from the National Film School."]
    attendus = [{("d:1877-05-13", "naissance", "james searle dawley"), ("d:1949-03-30", "mort", "james searle dawley")},
                {("d:1971-12-22", "naissance", "xawery żuławski")},
                {("d:2003-00-00", "publication", "blind shaft")},
                {("d:1980-06-12", "publication", "film"), ("d:1994-00-00", "mort", "xawery żuławski")},
                {("d:1995-00-00", "moment", "graduate")}]
    for phrase, attendu, mots in zip(phrases, attendus, analyser(phrases)):
        mots = ramener_pronoms(fusionner_noms_propres(detecter_dates(mots)), "Xawery Żuławski")
        assert set(regles_dates(mots)) >= attendu, (phrase, regles_dates(mots))


def test_ingestion_et_resolution():
    t = takalaya.Takalaya("en", **FAMILLES)
    ing = Ingestion(t)
    for n, mots in enumerate(analyser(["James Searle Dawley (May 13, 1877 – March 30, 1949) was an American producer.",
                                       "Blind Shaft is a 2003 film."])):
        ing.document(mots, ["James Searle Dawley", "Blind Shaft"][n])
    assert ing.rapport()["liens_dates"] >= 3
    r = Resolveur(t)
    naissance, _ = r.resoudre("May 13, 1877")
    assert naissance and t.render(naissance[0]) == "date{valeur: 18770513}"
    dawley, _ = r.resoudre("James Searle Dawley")
    assert t.weight(dawley[0], t.vocabulary_id("naissance"), naissance[0]) == 1
    assert r.resoudre("1 January 1700") == ([], "valeur numérique")        # une date que la base n'a pas
    annee, _ = r.resoudre("2003")
    assert t.weight(t.id("blind shaft"), t.vocabulary_id("publication"), annee[0]) == 1


def test_sujet_au_titre():
    """Le sujet de la première phrase prend la forme du titre ; les dates et l'alias suivent (entites.ramener_sujet_au_titre)."""
    from ingestion.entites import ramener_sujet_au_titre
    phrases = ["Charles Joel Saunders (8 April 1904 – April 1997) was an English film director and brother of Red Saunders.",
               "Alice Marie Angèle Pasquier (November 16, 1833 – May 25, 1914), better known by her stage name Madame Pasca, was a French stage actress.",
               "The film was released on 12 June 1980."]
    titres = ["Charles Saunders (director)", "Madame Pasca", "Blind Shaft"]
    attendus = [("charles saunders", "charles joel saunders"), ("madame pasca", "alice marie angèle pasquier"), (None, None)]
    for phrase, titre, (forme, alias), mots in zip(phrases, titres, attendus, analyser(phrases)):
        mots = ramener_pronoms(fusionner_titre(fusionner_noms_propres(detecter_dates(mots)), titre), titre)
        mots, obtenu = ramener_sujet_au_titre(mots, titre)
        assert obtenu == alias, (phrase, obtenu)
        if forme:
            assert mots[0].base == forme and mots[0].relation == "nsubj"
            assert (next(d for d, r, _ in regles_dates(mots) if r == "naissance"), "naissance", forme) in regles_dates(mots)
    # dans la base : la naissance au titre, et l'alias
    t = takalaya.Takalaya("en", **FAMILLES)
    ing = Ingestion(t)
    for n, mots in enumerate(analyser(phrases[:2])):
        ing.document(mots, titres[n])
    r = Resolveur(t)
    naissance, _ = r.resoudre("8 April 1904")
    assert t.weight(t.id("charles saunders"), t.vocabulary_id("naissance"), naissance[0]) == 1
    assert t.id("charles joel saunders") in [c for c, _ in t.links(t.id("charles saunders"), t.role("alias"))]
    mort, _ = r.resoudre("May 25, 1914")
    assert t.weight(t.id("madame pasca"), t.vocabulary_id("mort"), mort[0]) == 1


def test_parenthese_du_sujet():
    """La parenthèse biographique lue par la position (dates.parenthese_du_sujet) : lieux et nom de naissance dedans."""
    from ingestion.dates import liens_de_la_parenthese
    phrases = ["Michael Doeberl( 15 January 1861, Waldsassen – 24 March 1928, Partenkirchen) was a German historian who specialized in Bavarian history.",
               "Cornel Wilde( born Kornél Lajos Weisz; October 13, 1912 – October 16, 1989) was a Hungarian- American actor and film director.",
               "Jim Wynorski (born August 14, 1950 in Glen Cove, Long Island, New York) is an American screenwriter, director, and producer."]
    titres = ["Michael Doeberl", "Cornel Wilde", "Jim Wynorski"]
    dates_attendues = [{("d:1861-01-15", "naissance", "michael doeberl"), ("d:1928-03-24", "mort", "michael doeberl")},
                       {("d:1912-10-13", "naissance", "cornel wilde"), ("d:1989-10-16", "mort", "cornel wilde")},
                       {("d:1950-08-14", "naissance", "jim wynorski")}]
    liens_attendus = [{("michael doeberl", "lieu_naissance", "waldsassen"), ("michael doeberl", "lieu_mort", "partenkirchen")},
                      {("cornel wilde", "alias", "kornél lajos weisz")}, set()]
    for phrase, titre, dates, liens, mots in zip(phrases, titres, dates_attendues, liens_attendus, analyser(phrases)):
        mots = ramener_pronoms(fusionner_titre(fusionner_noms_propres(detecter_dates(mots)), titre), titre)
        assert set(regles_dates(mots)) >= dates, (phrase, regles_dates(mots))
        assert set(liens_de_la_parenthese(mots)) >= liens, (phrase, liens_de_la_parenthese(mots))


def test_titre_forme_ecrite_et_participe_coordonne():
    """« Tangled Destinies » (bases « tangled destiny ») est fusionné sur la forme écrite ; « directed and written by Y » donne Y agent
    des deux verbes et le titre patient."""
    from ingestion.entites import propager_sujet_relatives
    phrases = ["Tangled Destinies is a 1932 American film directed by Frank R. Strayer.",
               "Crimen a las tres is a Argentine crime film directed and written by Luis Saslavsky.",
               "Heroes of the Street is a 1922 American silent crime drama film directed by William Beaudine."]
    titres = ["Tangled Destinies", "Crimen a las tres", "Heroes of the Street"]
    t = takalaya.Takalaya("en", **FAMILLES)
    ing = Ingestion(t)
    for phrase, titre, mots in zip(phrases, titres, analyser(phrases)):
        m = ramener_pronoms(fusionner_titre(fusionner_noms_propres(detecter_dates(mots)), titre), titre)
        assert m[0].base == titre.lower() and m[0].categorie == "PROPN", (phrase, [x.base for x in m[:3]])
        ing.document(mots, titre)
    rendus = {t.render(e) for n in ("tangled destinies", "crimen a las tres", "heroes of the street") for e in t.occurrences_all(t.id(n))}
    assert "direct{agent: frank r. strayer, patient: tangled destinies}" in rendus, rendus
    assert "write{agent: luis saslavsky, patient: crimen a las tres}" in rendus, rendus
    assert any(r.startswith("direct{") and "agent: luis saslavsky" in r and "patient: crimen a las tres" in r for r in rendus), rendus
    assert "direct{agent: william beaudine, patient: heroes of the street}" in rendus, rendus
    annee, _ = Resolveur(t).resoudre("1922")
    assert t.weight(t.id("heroes of the street"), t.vocabulary_id("publication"), annee[0]) == 1


def test_une_seule_date_de_mort_par_personne():
    """« (March 25, 1926 – April 9, 1996) … He died of cancer on April 8, 1996. » : la parenthèse biographique l'emporte, une seule mort
    (quatrième campagne : deux dates de mort à compte 1 faisaient répondre l'une ou l'autre)."""
    from ingestion.entites import ramener_sujet_au_titre
    titre = "Paul Leder"
    for mots in analyser(["Paul Leder (March 25, 1926 – April 9, 1996) was an American film director. He died of cancer on April 8, 1996."]):
        mots = ramener_pronoms(fusionner_titre(fusionner_noms_propres(detecter_dates(mots)), titre), titre)
        mots, _ = ramener_sujet_au_titre(mots, titre)
        dates = regles_dates(mots)
        morts = [(d, p) for d, r, p in dates if r == "mort"]
        assert morts == [("d:1996-04-09", "paul leder")], dates
        assert [(d, p) for d, r, p in dates if r == "naissance"] == [("d:1926-03-25", "paul leder")]


def test_annees_anciennes_designation_et_mort():
    """Sous l'an 1000 : la désignation « of X » du sujet sautée (« Oda of Metz (ca. 910 – …) »), un nombre devant une date complète
    (« (899 – August 15, 932) »), « after 823 », et « died 834 » ; « (r. 405–420) » (un règne) ne donne pas de mort."""
    phrases = ["Oda of Metz (ca. 910 – 10 April 963) was a German noblewoman.",
               "Ma Xisheng (899 – August 15, 932) was the second ruler of Chu.",
               "Maria of Amnia (770 – after 823) was a Byzantine empress.",
               "Wang Tingcou (died 834) was a general of the Chinese dynasty Tang."]
    titres = ["Oda of Metz", "Ma Xisheng", "Maria of Amnia", "Wang Tingcou"]
    attendus = [("d:0910-00-00", "naissance"), ("d:0899-00-00", "naissance"), ("d:0823-00-00", "mort"), ("d:0834-00-00", None)]
    for phrase, titre, (date, role), mots in zip(phrases, titres, attendus, analyser(phrases)):
        mots = ramener_pronoms(fusionner_titre(fusionner_noms_propres(detecter_dates(mots)), titre), titre)
        assert date in {m.base for m in mots}, (phrase, [m.base for m in mots])
        if role is not None:
            assert (date, role) in {(d, r) for d, r, _ in regles_dates(mots)}, (phrase, regles_dates(mots))
    mots = detecter_dates(next(analyser(["Jeonji of Baekje (died 420) (r. 405–420) was the eighteenth king of Baekje."])))
    assert "d:0405-00-00" not in {m.base for m in mots}


def test_est_date_refuse_un_nom_au_prefixe_de_date():
    """« D:Ream » en minuscules commence par « d: » : ce n'est pas une date (l'ingestion de 2wiki-tout s'arrêtait dessus)."""
    from ingestion.dates import est_date
    assert est_date("d:1899-12-06") and est_date("d:1994-00-00")
    assert not est_date("d:ream") and not est_date("d:") and not est_date("d:1899")
