"""Vérifie les autres noms de l'article (ingestion/autres_noms.py) : les alias lus dans la première phrase brute, sur des phrases réelles des
contextes de 2Wiki, et ceux qui ne doivent pas l'être (un morceau du titre, une liste)."""
from __future__ import annotations

from cortex.analyse import analyser
from ingestion.autres_noms import autres_noms_de_l_article


def _noms(phrase: str, titre: str) -> list[str]:
    return autres_noms_de_l_article(next(analyser([phrase])), titre)


def test_nom_qui_ouvre_la_phrase_et_designation():
    noms = _noms("Infante D. Pedro, Duke of Coimbra, (9 December 1392 – 20 May 1449) was a Portuguese infante of the House of Aviz.",
                 "Peter, Duke of Coimbra")
    assert "infante d. pedro duke of coimbra" in noms, noms


def test_marques_d_autre_nom():
    noms = _noms("Frances Carr, Countess of Somerset (31 May 1590 – 23 August 1632), born Frances Howard, was an English noblewoman.",
                 "Frances Carr, Countess of Somerset")
    assert noms == ["frances howard"], noms
    noms = _noms("Léonor (also known as Mistress of the Devil) is a 1975 French-Italian-Spanish horror film directed by Juan Luis Buñuel.",
                 "Léonor")
    assert "mistress of the devil" in noms, noms
    # une œuvre : son titre dans une autre langue
    noms = _noms("Passport to Rio (Spanish: Pasaporte a Río) is a 1948 Argentine crime film, directed by Daniel Tinayre.", "Passport to Rio")
    assert "pasaporte a río" in noms, noms


def test_rien_qui_ne_soit_un_autre_nom():
    # « thomas robinson » est un morceau du titre suivi d'un ordinal : un autre Thomas Robinson, pas un alias
    assert "thomas robinson" not in _noms("Thomas Robinson, 1st Baron Grantham, (ca. 1695 – 30 September 1770), was a British diplomat.",
                                          "Thomas Robinson, 1st Baron Grantham")
    # une liste sans ses virgules n'est pas un nom
    noms = _noms("Blondy (also known as Blondie, Germacide, and Vortex) is a 1976 erotic thriller film directed by Sergio Gobbi.",
                 "Vortex (1976 film)")
    assert not any("germacide" in n and "blondie" in n for n in noms), noms
