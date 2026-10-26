"""Vérifie le voisinage d'un nom (ingestion/regles/voisinage.py) et les règles qui s'en servent : les deux lecteurs appris
(`regles/lecteur_appris.contredit_par_le_voisinage`, `regles/lecteur_paragraphe.contredit_dans_le_paragraphe`) et l'englobant des lieux
(`regles/lieux._ecrire_les_lieux`), sur des phrases réelles de 2Wiki où la base canonique du 26 octobre 2026 écrivait une valeur fausse.
"""
from __future__ import annotations

from cortex.analyse import analyser
from ingestion.dates import detecter_dates
from ingestion.entites import forme_du_titre, fusionner_noms_propres, fusionner_titre, propager_sujet_relatives, ramener_pronoms
from ingestion.regles import lecteur_paragraphe as lp
from ingestion.regles import voisinage as v
from ingestion.regles.lieux import regle as regle_lieux


def _mots(texte: str, titre: str) -> list:
    """Le paragraphe analysé comme dans l'ingestion (dates, noms propres, titre, pronoms, relatives), en une liste de mots."""
    sortie = []
    for mots in analyser([texte]):
        mots = detecter_dates(mots)
        mots = ramener_pronoms(fusionner_titre(fusionner_noms_propres(mots), titre), titre)
        sortie += propager_sujet_relatives(mots)
    return sortie


def _parente_contredite(mots, objet: str, sujet: str) -> bool:
    return v.toutes_les_mentions(mots, objet, lambda k: v.parent_d_un_autre(mots, k, sujet) or v.autre_parente(mots, k) is not None)


def test_le_pere_de_la_mere_n_est_pas_le_pere():
    titre = "Alix de Montmorency"
    mots = _mots("Alix de Montmorency (died 24 February 1221) was a French noblewoman. Her parents were Bouchard V de Montmorency and "
                 "Laurette, daughter of Baldwin IV, Count of Hainaut and Alice of Namur.", titre)
    sujet = forme_du_titre(titre)
    assert _parente_contredite(mots, "Baldwin IV, Count of Hainaut", sujet)        # le grand-père maternel
    assert not _parente_contredite(mots, "Bouchard V de Montmorency", sujet)       # le père


def test_le_pere_d_une_epouse_et_le_fils_de_quelqu_un():
    titre = "Magnus, Prince of Anhalt-Köthen"
    mots = _mots("He was the third son of Adolph I, Prince of Anhalt-Köthen, by his wife Cordula, daughter of Albert III, Count of "
                 "Lindau-Ruppin.", titre)
    sujet = forme_du_titre(titre)
    assert _parente_contredite(mots, "Albert III, Count of Lindau-Ruppin", sujet)
    assert not _parente_contredite(mots, "Adolph I, Prince of Anhalt-Köthen", sujet)


def test_une_autre_parente_accolee():
    titre = "Robin Gibb"
    mots = _mots("Robin Gibb was a member of the Bee Gees with older brother Barry and fraternal twin brother Maurice.", titre)
    k = v.positions_du_nom(mots, "Barry")[0]
    assert v.autre_parente(mots, k) == "brother"
    mots = _mots("Robin Gibb was born in Douglas to English parents Hugh and Barbara Gibb.", titre)
    assert not _parente_contredite(mots, "Hugh", forme_du_titre(titre))


def test_le_sexe_par_le_voisinage():
    titre = "Paolo II Vitelli"
    mots = _mots("Paolo II Vitelli was the son of Angela de' Rossi and her second husband Alessandro Vitelli.", titre)
    assert v.sexe_par_le_voisinage(mots, v.positions_du_nom(mots, "Angela de' Rossi")[0]) == "f"
    assert lp.sexe_dans_le_paragraphe(mots, "Angela de' Rossi") == "f"
    titre = "Francisca Pizarro Yupanqui"
    mots = _mots("Francisca Pizarro Yupanqui was the daughter of Inés Yupanqui and Francisco Pizarro.", titre)
    assert v.sexe_par_le_voisinage(mots, v.positions_du_nom(mots, "Inés Yupanqui")[0]) == "f"


def test_une_autre_fonction_que_realiser():
    titre = "Those Merry Souls"
    mots = _mots("Those Merry Souls is a 1985 Hong Kong action comedy horror film directed by Lau Kar-wing and starring Yuen Biao and "
                 "Eric Tsang.", titre)
    assert v.autre_fonction_que_realiser(mots, v.positions_du_nom(mots, "Yuen Biao")[0]) == "star"
    assert v.autre_fonction_que_realiser(mots, v.positions_du_nom(mots, "Eric Tsang")[0]) == "star"
    assert v.autre_fonction_que_realiser(mots, v.positions_du_nom(mots, "Lau Kar-wing")[0]) is None
    titre = "Marmalade Revolution"
    mots = _mots("Marmalade Revolution is a 1980 Swedish drama film directed by and starring Erland Josephson.", titre)
    assert v.autre_fonction_que_realiser(mots, v.positions_du_nom(mots, "Erland Josephson")[0]) is None


def test_le_lieu_de_mort_doit_etre_dit():
    titre = "George Gershwin"
    mots = _mots("George Gershwin (September 26, 1898 – July 11, 1937) was an American composer. Gershwin moved to Hollywood and "
                 "composed numerous film scores.", titre)
    assert lp.contredit_dans_le_paragraphe("place of death", mots, "Hollywood", forme_du_titre(titre))
    titre = "Hugh MacDiarmid"
    mots = _mots("He died at his cottage Brownsbank, near Biggar, in 1978 at the age of 86.", titre)
    assert not lp.contredit_dans_le_paragraphe("place of death", mots, "Biggar", forme_du_titre(titre))
    titre = "William I van Brederode"
    mots = _mots("Willem van Brederode (1226/30 in Santpoort – 3 June 1285 in Velsen) was Lord of Brederode.", titre)
    assert not lp.contredit_dans_le_paragraphe("place of death", mots, "Velsen", forme_du_titre(titre))


def test_l_englobant_d_un_lieu_de_naissance():
    titre = "Gu Changwei"
    liens = set(regle_lieux(_mots("Gu was born in Xi'an, Shaanxi in the People's Republic of China.", titre), titre)[1])
    naissances = {c for s, r, c in liens if r == "lieu_naissance"}
    assert len(naissances) == 1 and "china" not in next(iter(naissances))         # un seul lieu de naissance, la ville
    assert any(r == "dans" and "china" in c for _, r, c in liens)                 # le pays en englobant
