"""Vérifie les corrections de l'écriture (26 octobre 2026, PLAN §7.4 « Les entités et l'écriture ») : les noms à chiffres, les dates
collées ou sous l'an 1000, les noms après « better known as », le découpage des événements trop longs, les refus comptés par motif."""
from __future__ import annotations

import takalaya

from cortex import comptage
from cortex.analyse import analyser
from cortex.comptage import declarer_noms_a_chiffres, forme_utile
from cortex.extraction import Mot
from ingestion.dates import (analyser_date_texte, detecter_dates, liens_de_la_parenthese, regles_dates,
                             reparer_nombres_colles)
from ingestion.entites import fusionner_noms_propres, fusionner_titre, ramener_pronoms
from ingestion.vers_takalaya import FAMILLES, PARTIES_MAX, Ingestion, decouper_parties


def _preparer(mots, titre):
    return ramener_pronoms(fusionner_titre(fusionner_noms_propres(detecter_dates(mots)), titre), titre)


def _dates_ecrites(mots, titre):
    """Les liens de dates que l'ingestion entière (`operations_du_document`) écrit pour ce document : {(date, rôle, porteur)}."""
    import ingestion.vers_takalaya as vt
    return {(o[3], o[2], o[1]) for o in vt.operations_du_document(mots, titre, set()) if o[0] == "lien_date"}


def test_noms_a_chiffres():
    """Un titre d'article à chiffre et un nom suivi d'un titre de noblesse numéroté sont des notions ; un ordinal seul ne l'est pas."""
    comptage.NOMS_A_CHIFFRES.clear()
    assert not forme_utile("45 fathers")
    assert declarer_noms_a_chiffres(["45 fathers", "99", "cat"]) == 1        # « 99 » : un nombre seul ; « cat » : pas de chiffre
    assert forme_utile("45 fathers")
    assert forme_utile("james cecil 4th earl of salisbury") and forme_utile("sir thomas lowther 2nd baronet")
    assert not forme_utile("2nd duke") and not forme_utile("9th") and not forme_utile("99") and not forme_utile("d:1937-00-00")
    comptage.NOMS_A_CHIFFRES.clear()


def test_titre_a_chiffre_ecrit_avec_sa_date():
    """« 45 Fathers is a 1937 American comedy film directed by James Tinling » : la date de publication et le réalisateur sont écrits."""
    import ingestion.vers_takalaya as vt
    comptage.NOMS_A_CHIFFRES.clear()
    declarer_noms_a_chiffres(["45 fathers"])
    base = takalaya.Takalaya("en", **FAMILLES)
    ing = Ingestion(base)
    phrase = "45 Fathers is a 1937 American comedy film directed by James Tinling."
    operations = vt.operations_du_document(next(iter(analyser([phrase]))), "45 Fathers", set())
    comptage.NOMS_A_CHIFFRES.clear()
    assert ("lien_date", "45 fathers", "publication", "d:1937-00-00") in operations, operations
    ing.appliquer(operations, "45 Fathers")
    assert base.id("45 fathers") is not None and ing.compteurs["erreurs_lien"] == 0


def test_nombres_colles():
    """Les nombres collés à un tiret ou à un mois (phrases réelles de 2Wiki) redeviennent des dates."""
    mots = [Mot("George", "george", "PROPN", "compound", 1), Mot("Sidney", "sidney", "PROPN", "nsubj", 7),
            Mot("October", "october", "PROPN", "appos", 1), Mot("4", "4", "NUM", "nummod", 2),
            Mot("1916May", "1916may", "PROPN", "appos", 2), Mot("5", "5", "NUM", "nummod", 4), Mot("2002", "2002", "NUM", "nummod", 4),
            Mot("was", "be", "AUX", "ROOT", -1)]
    repares = reparer_nombres_colles(mots)
    assert [m.base for m in repares] == ["george", "sidney", "october", "4", "1916", "may", "5", "2002", "be"]
    assert repares[1].gouverneur == 8 and repares[5].gouverneur == 4          # les gouverneurs renumérotés ; « may » dépend de « 1916 »
    assert [m.base for m in reparer_nombres_colles([Mot("1652–59", "1652–59", "NUM", "appos", -1)])] == ["1652", "1659"]
    phrases = ["George Sidney (October 4, 1916May 5, 2002) was an American film director and film producer.",
               "Florestano Vancini (Ferrara, 24 August 1926- Rome, 18 September 2008) was an Italian film director and screenwriter.",
               "Empress Matilda (c. 7 February 110210 September 1167), also known as the Empress Maude, was a claimant to the English throne."]
    titres = ["George Sidney", "Florestano Vancini", "Empress Matilda"]
    attendues = [{("d:1916-10-04", "naissance", "george sidney"), ("d:2002-05-05", "mort", "george sidney")},
                 {("d:1926-08-24", "naissance", "florestano vancini"), ("d:2008-09-18", "mort", "florestano vancini")},
                 {("d:1102-02-07", "naissance", "empress matilda"), ("d:1167-09-10", "mort", "empress matilda")}]
    for phrase, titre, dates, mots in zip(phrases, titres, attendues, analyser(phrases)):
        assert _dates_ecrites(mots, titre) >= dates, (phrase, _dates_ecrites(mots, titre))


def test_annees_sous_mille():
    """« Titus Flavius Josephus (37 – 100) », « Pope Gregory II( 669 – 11 February 731) », « 3 August 979 » ; le jour d'une date n'est pas
    une année."""
    assert analyser_date_texte("3 August 979") == "d:0979-08-03" and analyser_date_texte("August 15, 932") == "d:0932-08-15"
    assert analyser_date_texte("669") is None and analyser_date_texte("2003") == "d:2003-00-00"   # un nombre seul reste un nombre
    assert analyser_date_texte("Christopher Nolan") is None
    phrases = ["Titus Flavius Josephus (37 – 100) was a first-century Romano-Jewish historian.",
               "Pope Gregory II( 669 – 11 February 731) was Bishop of Rome from 19 May 715 to his death in 731."]
    titres = ["Josephus", "Pope Gregory II"]
    attendues = [{("d:0037-00-00", "naissance", "titus flavius josephus"), ("d:0100-00-00", "mort", "titus flavius josephus")},
                 {("d:0669-00-00", "naissance", "pope gregory ii"), ("d:0731-02-11", "mort", "pope gregory ii")}]
    for phrase, titre, dates, mots in zip(phrases, titres, attendues, analyser(phrases)):
        assert set(regles_dates(_preparer(mots, titre))) >= dates, (phrase, regles_dates(_preparer(mots, titre)))


def test_noms_apres_known_as_ne_sont_pas_des_lieux():
    """« Madame Pasca (November 16, 1833 – May 25, 1914), better known by her stage name Madame Pasca and also known as Alix Marie
    Pasquier » : avant, « alix marie pasquier » devenait son lieu de mort."""
    phrase = ("Alice Marie Angèle Pasquier (November 16, 1833 – May 25, 1914), better known by her stage name Madame Pasca and also known "
              "as Alix Marie Pasquier, was a French stage actress.")
    mots = _preparer(next(iter(analyser([phrase]))), "Madame Pasca")
    assert not [lien for lien in liens_de_la_parenthese(mots) if lien[1] == "lieu_mort"], liens_de_la_parenthese(mots)


def test_decouper_parties():
    """Un événement de plus de PARTIES_MAX parties est découpé : chaque morceau garde les parties uniques, aucune partie n'est perdue."""
    parties = [(1, 100)] + [(2, 200 + k) for k in range(9)]
    morceaux = decouper_parties(parties, PARTIES_MAX)
    assert len(morceaux) == 2 and all((1, 100) in m and len(m) <= PARTIES_MAX for m in morceaux)
    assert {p for m in morceaux for p in m} == set(parties)
    assert decouper_parties([(k, k) for k in range(9)], PARTIES_MAX) == [[(k, k) for k in range(9)]]   # pas de liste : rien à découper
    base = takalaya.Takalaya("en", **FAMILLES)
    ing = Ingestion(base)
    acteurs = [("patient", f"acteur {chr(97 + k)}") for k in range(9)]
    ing.evenement("star", [("agent", "time bandits")] + acteurs, False, None)
    assert ing.compteurs["evenements_decoupes"] == 1 and ing.compteurs["evenements"] == 2 and not ing.compteurs["evenements_tronques"]


def test_refus_comptes_par_motif():
    """Le lien réflexif n'est plus une erreur (il ne dit rien) ; un refus de takalaya est compté par son message."""
    base = takalaya.Takalaya("en", **FAMILLES)
    ing = Ingestion(base)
    ing.lien("robert le maçon", "alias", "robert le maçon")
    assert ing.compteurs["liens_reflexifs_ignores"] == 1 and ing.compteurs["erreurs_lien"] == 0
    ing.lien("cat", "polarité", "dog")     # un rôle réservé n'accepte que son vocabulaire
    assert ing.compteurs["erreurs_lien"] == 1 and len(ing.rapport()["refus_par_motif"]) == 1, ing.rapport()["refus_par_motif"]


def _operations(phrase, titre):
    import ingestion.vers_takalaya as vt
    return vt.operations_du_document(next(iter(analyser([phrase]))), titre, set())


def test_titres_a_ponctuation_et_titre_approche():
    """Le titre écrit avec sa ponctuation (« Diagnosis: Death », « Strangers' Meeting », « (Otto) ») ou à peu près (« For Love of an Enemy »
    sous « For the Love of an Enemy ») devient le sujet : le réalisateur est écrit pour lui."""
    from ingestion.entites import forme_du_titre
    assert forme_du_titre("(Otto)") == "otto" and forme_du_titre("Charles Saunders (director)") == "charles saunders"
    cas = [("Diagnosis: Death is a 2009 horror comedy film made in New Zealand, directed by Jason Stutter.", "Diagnosis: Death",
            "diagnosis: death", "jason stutter"),
           ("Strangers' Meeting is a 1957 crime drama film directed by Robert Day and starring Peter Arne.", "Strangers' Meeting",
            "strangers' meeting", "robert day"),
           ("(Otto) is a 2015 Dutch animated short film directed by Job Roggeveen.", "(Otto)", "otto", "job roggeveen"),
           ("For Love of an Enemy is a one-reel 1911 American motion picture produced by Kalem Company and directed by Sidney Olcott.",
            "For the Love of an Enemy", "for the love of an enemy", "sidney olcott")]
    for phrase, titre, sujet, realisateur in cas:
        evenements = [o for o in _operations(phrase, titre) if o[0] == "evenement" and o[1] == "direct"]
        assert any(("patient", sujet) in o[2] and ("agent", realisateur) in o[2] for o in evenements), (phrase, evenements)


def test_sujet_de_la_copule_au_titre():
    """« Adieu Bonaparte or Bonaparte in Egypt (translit. Weda'an Bonapart) is a 1985 … film directed by Youssef Chahine », « Gérard Oury(
    born Max-Gérard Houry Tannenbaum; 29 April 1919 – 20 July 2006) was … », « Violette, Lady Gardiner( …), known professionally as Muriel
    Box, was … » : les faits vont au titre, l'autre nom devient un alias."""
    ops = _operations("Adieu Bonaparte or Bonaparte in Egypt (translit. Weda'an Bonapart) is a 1985 Egyptian-French historical drama film "
                      "directed by Youssef Chahine.", "Adieu Bonaparte")
    assert ("lien_date", "adieu bonaparte", "publication", "d:1985-00-00") in ops, ops
    ops = _operations("Gérard Oury( born Max- Gérard Houry Tannenbaum; 29 April 1919 – 20 July 2006) was a French film director, actor and "
                      "writer.", "Gérard Oury")
    assert ("lien_date", "gérard oury", "naissance", "d:1919-04-29") in ops, ops
    ops = _operations("Violette, Lady Gardiner( 22 September 1905 – 18 May 1991), known professionally as Muriel Box, was an English "
                      "screenwriter and director.", "Muriel Box")
    assert ("lien_date", "muriel box", "mort", "d:1991-05-18") in ops, ops


def test_marques_et_lieux_communs():
    """« (d. 20 March 851) » est une mort ; « died at the age of 53 » n'est pas un lieu de mort, « died in Dundee » en est un."""
    ops = _operations("Ermengarde of Tours (d. 20 March 851) was the daughter of Hugh of Tours.", "Ermengarde of Tours")
    assert ("lien_date", "ermengarde of tours", "mort", "d:0851-03-20") in ops, ops
    ops = _operations("John Smith died in Dundee at the age of 53.", "John Smith")
    morts = [o[2] for o in ops if o[0] == "evenement" and o[1] == "die"]
    assert morts and all(("lieu", "age") not in p for p in morts) and any(("lieu", "dundee") in p for p in morts), morts


def test_titre_sujet_d_une_copule_sans_sujet():
    """« Wearing Velvet Slippers under a Golden Umbrella (Pronounced as Katipa Phanat See Shwe Htee Hsaung) is a 1970 Burmese film directed
    by Maung Wunna » : la parenthèse prise pour une proposition sujet laissait `direct` sans patient. « Laurent Tirard( born 18 February
    1967) is … » : « is » auxiliaire de « born », rien ne change."""
    titre = "Wearing Velvet Slippers under a Golden Umbrella"
    ops = _operations(titre + " (Pronounced as Katipa Phanat See Shwe Htee Hsaung) is a 1970 Burmese film directed by Maung Wunna.", titre)
    directs = [o[2] for o in ops if o[0] == "evenement" and o[1] == "direct"]
    assert any(("patient", titre.lower()) in p and ("agent", "maung wunna") in p for p in directs), directs
    ops = _operations("Laurent Tirard( born 18 February 1967) is a French film director and screenwriter.", "Laurent Tirard")
    assert ("lien_date", "laurent tirard", "naissance", "d:1967-02-18") in ops, ops


def test_alias_de_sortie():
    """« The Working Class Goes to Heaven (released in the US as Lulu the Tool) is a 1971 political drama film directed by Elio Petri » :
    le titre de sortie est un alias du titre."""
    titre = "The Working Class Goes to Heaven"
    ops = _operations(titre + " (released in the US as Lulu the Tool) is a 1971 political drama film directed by Elio Petri.", titre)
    assert ("lien", "the working class goes to heaven", "alias", "lulu the tool") in ops, [o for o in ops if o[0] == "lien"]


def _liens(phrase, titre, roles):
    return {o[1:] for o in _operations(phrase, titre) if o[0] == "lien" and o[2] in roles}


def test_lieu_devant_la_date_de_naissance():
    """« (Latacunga, 1903 – Caracas, 2002) » : Latacunga est la naissance, Caracas la mort (avant : deux lieux de naissance, Latacunga
    collé au nom puis effacé) ; « (also known as Hsinbyushin; 1323–1384) » : un nom, pas un lieu."""
    liens = _liens("Alfonso Rumazo González (Latacunga, 1903 – Caracas, 2002) was an Ecuadorian writer, historian and literary critic.",
                   "Alfonso Rumazo González", ("lieu_naissance", "lieu_mort"))
    assert liens == {("alfonso rumazo gonzález", "lieu_naissance", "latacunga"), ("alfonso rumazo gonzález", "lieu_mort", "caracas")}, liens
    assert ("abner benaim", "lieu_naissance", "panamá") in _liens("Abner Benaim (Panamá, 1971) is a Panamanian film director.",
                                                                  "Abner Benaim", ("lieu_naissance",))
    assert not _liens("Binnya U (also known as Hsinbyushin; 1323–1384) was king of Martaban–Hanthawaddy from 1348 to 1384.", "Binnya U",
                      ("lieu_naissance",))


def test_ce_film_la_partition_et_la_cause():
    """« This film was written by … and directed by Giuseppe Vari », « The original music score was composed by Michel Colombier » (article
    d'un film) : le titre ; « died of a heart attack » : `die{cause: heart attack}`."""
    t = "Attack of the Normans"
    ops = _operations(t + " is a 1962 Italian film set in England. This film was written by Nino Stresa and directed by Giuseppe Vari.", t)
    assert any(o[1] == "direct" and ("patient", t.lower()) in o[2] for o in ops if o[0] == "evenement"), ops
    t = "How Stella Got Her Groove Back"
    ops = _operations(t + " is a 1998 American romantic comedy-drama film directed by Kevin Rodney Sullivan. The original music score was "
                      "composed by Michel Colombier.", t)
    assert any(o[1] == "compose" and ("patient", t.lower()) in o[2] and ("agent", "michel colombier") in o[2]
               for o in ops if o[0] == "evenement"), ops
    ops = _operations("On 15 April 1984, Tommy Cooper died of a heart attack live on television.", "Tommy Cooper")
    assert any(o[1] == "die" and ("cause", "attack") in o[2] for o in ops if o[0] == "evenement"), ops   # « heart attack » : un groupe hors corpus


def test_pays_par_la_premiere_phrase():
    """« Glött is a river of Bavaria, Germany », « Gosarji railway station is located in … Sindh province of the Pakistan » → pays ; une
    personne ou une œuvre n'en reçoit pas par cette règle."""
    assert ("glött", "pays", "germany") in _liens("Glött is a river of Bavaria, Germany.", "Glött (river)", ("pays",))
    assert ("gosarji railway station", "pays", "pakistan") in _liens(
        "Gosarji railway station is located in Gosarji village, Sukkur district of Sindh province of the Pakistan.", "Gosarji railway station",
        ("pays",))
    assert not _liens("Alfred Hitchcock was an English film director and producer who worked in the United States.", "Alfred Hitchcock",
                      ("pays",))
    assert ("attack of the normans", "pays", "england") not in _liens("Attack of the Normans is a 1962 Italian film set in England.",
                                                                      "Attack of the Normans", ("pays",))


def test_un_document_qui_plante_est_compte():
    """Un titre qui n'est qu'une parenthèse ne fait plus planter la coréférence ; et si une règle plante sur un document, l'ingestion le
    compte (`documents_en_erreur`) au lieu de s'arrêter."""
    import takalaya
    from cortex.analyse import analyser
    from ingestion import vers_takalaya as vt
    from ingestion.entites import nom_de_famille_du_titre
    mots = next(iter(analyser(["Otto is a German film."])))
    assert nom_de_famille_du_titre(mots, "(Otto)") is None
    t = takalaya.Takalaya("en", **vt.FAMILLES)
    ing = vt.Ingestion(t)
    ing.appliquer([("erreur_document", "X", "IndexError: essai")], "X")
    assert ing.rapport()["documents_en_erreur"] == 1 and ing.rapport()["exemples_documents_en_erreur"][0]["titre"] == "X"
    garde = vt.operations_du_document
    try:
        vt.operations_du_document = lambda *a, **k: (_ for _ in ()).throw(IndexError("essai"))
        assert vt.operations_sures(mots, "X", set(), 0)[0][0] == "erreur_document"
    finally:
        vt.operations_du_document = garde
