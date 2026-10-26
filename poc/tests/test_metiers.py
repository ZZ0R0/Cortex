"""Vérifie les deux corrections des métiers (PLAN §8.13) sur des phrases réelles de wikidata-test : le métier écrit sans son gentilé
(`lieux.metier_sans_gentile`, `vers_takalaya.identites_sans_gentile`) et la liste d'attributs lue en entier
(`extraction.sujets_des_attributs_coordonnes`, `lieux.membre_de_liste_admis`)."""
from __future__ import annotations

import pytest

import ingestion.vers_takalaya as vt
from cortex.analyse import analyser
from ingestion.regles.lieux import designe_une_fonction, membre_de_liste_admis, metier_sans_gentile, nationalites_du_texte


def _liens(phrase: str, titre: str, groupes: set[str] = frozenset(), roles=("identite", "nationalite", "pays")) -> set[tuple]:
    """Les liens de ces rôles que l'ingestion entière écrit pour cette phrase, avec ces groupes nominaux connus (le comptage de wikidata-test
    les retient au seuil 3)."""
    vt.charger_regles()
    mots = next(iter(analyser([phrase])))
    lg_max = max((g.count(" ") + 1 for g in groupes), default=0)
    return {o[1:] for o in vt.operations_du_document(mots, titre, set(groupes), lg_max) if o[0] == "lien" and o[2] in roles}


def test_metier_sans_gentile():
    assert metier_sans_gentile("american lawyer") == "lawyer"
    assert metier_sans_gentile("pakistani television actress") == "television actress"
    assert metier_sans_gentile("austrian american film director") == "film director"
    assert metier_sans_gentile("south korean actor") == "actor"
    assert metier_sans_gentile("new zealand rugby union footballer") == "rugby union footballer"
    # le gentilé qualifie autre chose que la personne : rien n'est retiré
    assert metier_sans_gentile("american football player") == "american football player"
    assert metier_sans_gentile("french horn player") == "french horn player"
    assert metier_sans_gentile("dominican friar") == "dominican friar"
    assert metier_sans_gentile("english football league player") == "english football league player"
    # la tête n'est pas un métier : un mot, un nom de famille, une œuvre
    assert metier_sans_gentile("english word") == "english word"
    assert metier_sans_gentile("italian surname") == "italian surname"
    assert metier_sans_gentile("english language film") == "english language film"
    assert metier_sans_gentile("chinese film") == "chinese film"
    assert metier_sans_gentile("polish") == "polish"


def test_designe_une_fonction():
    for tete in ("lawyer", "actress", "politician", "quarterback", "neuroscientist", "climatologist", "businessman"):
        assert designe_une_fonction(tete), tete
    for tete in ("film", "surname", "word", "border", "business", "german", "woman", "people", "illness"):
        assert not designe_une_fonction(tete), tete


def test_gentile_qui_qualifie_pas_de_nationalite():
    assert nationalites_du_texte("american football player") == []
    assert nationalites_du_texte("french horn player") == []
    assert nationalites_du_texte("british museum curator") == []
    assert nationalites_du_texte("american lawyer") == ["american"]
    # « an American football quarterback » analysé en trois mots : la nationalité n'est pas écrite non plus
    liens = _liens("Gary Owen Lane (December 21, 1942 – June 27, 2003) was an American football quarterback and American football official.",
                   "Gary Lane (gridiron football)")
    assert not {l for l in liens if l[1] == "nationalite"}
    assert ("gary lane", "identite", "quarterback") in liens


def test_trenor_park_metier_seul_et_liste_entiere():
    liens = _liens("Trenor William Park (December 8, 1823 – December 13, 1882) was an American lawyer, political figure, and businessman.",
                   "Trenor W. Park", {"american lawyer", "political figure"})
    assert {("trenor w. park", "identite", "lawyer"), ("trenor w. park", "identite", "political figure"),
            ("trenor w. park", "identite", "businessman"), ("trenor w. park", "nationalite", "united states")} <= liens
    assert ("trenor w. park", "identite", "american lawyer") not in liens


def test_smolen_liste_entiere():
    liens = _liens("Bogdan Smoleń (9 June 1947 – 15 December 2016) was a Polish comedian, singer and actor.", "Bohdan Smoleń")
    assert {("bohdan smoleń", "identite", m) for m in ("comedian", "singer", "actor")} <= liens
    assert ("bohdan smoleń", "nationalite", "poland") in liens


def test_naheed_shabbir_qualificatif_garde():
    liens = _liens("Naheed Shabbir or Naheed Shabeer is a Pakistani television actress and model.", "Naheed Shabbir",
                   {"pakistani television actress"})
    assert {("naheed shabbir", "identite", "television actress"), ("naheed shabbir", "identite", "model"),
            ("naheed shabbir", "nationalite", "pakistan")} <= liens


def test_gurilyov_liste_mal_lue():
    # l'analyse lit « composer » en nmod de « music teacher », « pianist » et « violinist » en conj de « composer »
    liens = _liens("Aleksander L'vovich Gurilyov (Russian: Александр Львович Гурилёв) was a composer, pianist, violinist, and music teacher "
                   "who largely enriched the traditional romantic Russian repertoire through his solid technical accomplishments.",
                   "Aleksander Gurilyov", {"music teacher"})
    assert {("aleksander gurilyov", "identite", m) for m in ("composer", "pianist", "violinist", "music teacher")} <= liens


def test_gardes_de_la_liste():
    # un pluriel à possessif après un attribut au singulier : une autre proposition
    liens = _liens("In 1881 Mrs Neaves is a widow and her three unmarried daughters live with her, along with seven servants.",
                   "The Georgian House, Edinburgh")
    assert ("mrs neaves", "identite", "daughter") not in liens
    # « portrait » n'est pas un métier : seul « figurative painter » suit « artist »
    liens = _liens("Sara Wells Page (1855–1943) was a British artist, portrait and figurative painter, of the Victorian and Edwardian eras.",
                   "Sara Page")
    assert ("sara page", "identite", "painter") in liens and ("sara page", "identite", "portrait") not in liens
    # « their damaging winds » se coordonne au complément « thunderstorms », pas à l'attribut
    liens = _liens("Project NIMROD (Northern Illinois Meteorological Research On Downburst) was a meteorological field study of severe "
                   "thunderstorms and their damaging winds conducted by the National Center for Atmospheric Research.", "Project NIMROD",
                   {"field study", "severe thunderstorm"})
    assert ("project nimrod", "identite", "wind") not in liens


def test_membre_de_liste_admis():
    assert membre_de_liste_admis("american lawyer", "businessman")
    assert membre_de_liste_admis("village", "municipality")
    assert not membre_de_liste_admis("artist", "portrait")
    assert not membre_de_liste_admis("station", "hub")


@pytest.mark.parametrize("nom", ["attributs_coordonnes", "metier_sans_gentile"])
def test_temoins(monkeypatch, nom):
    monkeypatch.setenv("CORTEX_SANS_CORRECTION", nom)
    liens = _liens("Trenor William Park (December 8, 1823 – December 13, 1882) was an American lawyer, political figure, and businessman.",
                   "Trenor W. Park", {"american lawyer", "political figure"})
    if nom == "attributs_coordonnes":
        assert ("trenor w. park", "identite", "businessman") not in liens and ("trenor w. park", "identite", "lawyer") in liens
    else:
        assert ("trenor w. park", "identite", "american lawyer") in liens and ("trenor w. park", "identite", "businessman") in liens


def test_qualite_plutot_qu_identite():
    # « a member of the Kabaret Tey » est un rapport, pas un métier ; « was featured » n'est pas un attribut
    liens = _liens("Bogdan Smoleń (9 June 1947 – 15 December 2016) was a Polish comedian, singer and actor. He was a member of the "
                   "Kabaret Tey and was featured in the television show.", "Bohdan Smoleń", roles=("identite", "qualite"))
    assert ("bohdan smoleń", "qualite", "member") in liens and ("bohdan smoleń", "identite", "member") not in liens
    assert ("bohdan smoleń", "identite", "comedian") in liens
    # un adjectif ou un participe attribut : une qualité
    liens = _liens("Trenor Park was most notable as a founder of the Republican Party. He was married to Laura Hall.", "Trenor W. Park",
                   roles=("identite", "qualite"))
    assert {("trenor w. park", "qualite", "notable"), ("trenor w. park", "qualite", "married")} <= liens
    assert not {l for l in liens if l[1] == "identite"}


def test_qualite_temoin(monkeypatch):
    monkeypatch.setenv("CORTEX_SANS_CORRECTION", "identite_non_attribut")
    liens = _liens("He was a member of the Kabaret Tey.", "Bohdan Smoleń", roles=("identite", "qualite"))
    assert ("bohdan smoleń", "identite", "member") in liens


def test_adjectif_a_article_est_un_nom():
    # « Edit Doron is an Israeli academic » : l'analyse de l'article entier lit « academic » en ADJ ; après « an », c'est un nom
    from cortex.extraction import Mot, _attribut_de_sorte
    mots = [Mot("Doron", "edit doron", "PROPN", "nsubj", 1), Mot("is", "be", "AUX", "ROOT", -1), Mot("an", "an", "DET", "det", 4),
            Mot("Israeli", "israeli", "ADJ", "amod", 4), Mot("academic", "academic", "ADJ", "attr", 1)]
    assert _attribut_de_sorte(mots, 4)
    mots[2] = Mot("most", "most", "ADV", "advmod", 4)
    assert not _attribut_de_sorte(mots, 4)
