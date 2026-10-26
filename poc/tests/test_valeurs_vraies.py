"""Vérifie les deux corrections de mesure des bancs (PLAN §8.13) : le nom de l'objet (défaut A) et l'autre valeur vraie (défaut B).

Cas : sur une base minuscule ingérée (« Betinho is a Portuguese footballer », William Trager à Rutgers puis à Harvard), le fait (Betinho,
occupation, association football player) est absent sous le libellé et écrit juste sous la forme trouvée « footballer » ; un alias seul
ne compte que si une phrase l'écrit ; (William Trager, educated at, Harvard University) reste « écrit faux », classé « autre valeur vraie
seulement » quand Rutgers est une valeur vraie de Wikidata, « vraiment faux » sinon ; le verdict strict a sa variante « parmi les valeurs
vraies » sans changer le strict ; un nom plus court que la valeur (« university ») n'est jamais une autre valeur vraie ; les noms et les
valeurs sont lus dans une base Wikidata minuscule au schéma de `wikidata_enwiki.sqlite` ; 2Wiki est relié par `evidences_id` ou par le titre.
"""
from __future__ import annotations

import sqlite3
from collections import Counter

import pytest
import takalaya

from cortex.analyse import analyser
from ingestion.vers_takalaya import FAMILLES, Ingestion
from mesures.banc_extracteur import Banc, compter_valeurs_vraies, lecture_stricte, relier_a_wikidata
from mesures.valeurs_vraies import ValeursVraies, nomme_la_valeur

PHRASES = ["Betinho is a Portuguese footballer who plays as a striker.",
           "William Trager was an American parasitologist. He received his degree from Rutgers University in 1930. "
           "He then moved to Harvard University where he was a graduate student."]
TITRES = ["Betinho", "William Trager"]
RUTGERS = {"qid": 499451, "tolerants": ["Rutgers University"], "exacts": []}


@pytest.fixture(scope="module")
def banc():
    t = takalaya.Takalaya("en", **FAMILLES)
    ing = Ingestion(t)
    for titre, mots in zip(TITRES, analyser(PHRASES)):
        ing.document(mots, titre)
    return Banc(t)


def question() -> dict:
    return {"question": "", "context": [[TITRES[0], [PHRASES[0]]],
                                        [TITRES[1], ["William Trager was an American parasitologist.",
                                                     "He received his degree from Rutgers University in 1930.",
                                                     "He then moved to Harvard University where he was a graduate student."]]]}


def test_nom_de_l_objet_forme_trouvee(banc):
    """Défaut A : le libellé Wikidata n'est pas dans le texte, la forme trouvée l'est."""
    q = question()
    assert banc.verdict(q, "Betinho", "occupation", "association football player")["verdict"] == "absent des paragraphes"
    v = banc.verdict(q, "Betinho", "occupation", "association football player", noms_objet=["footballer"])
    assert v["verdict"] == "écrit juste" and v["base"] == ["betinho →identite→ footballer"]


def test_alias_exact_et_ecrit(banc):
    """Défaut A : un alias compte s'il est la valeur de la base ET écrit dans une phrase ; « soccer player » n'est écrit nulle part."""
    q = question()
    assert banc.verdict(q, "Betinho", "occupation", "association football player", exacts_objet=["footballer"])["verdict"] == "écrit juste"
    assert banc.verdict(q, "Betinho", "occupation", "association football player",
                        exacts_objet=["soccer player"])["verdict"] == "absent des paragraphes"


def test_autre_valeur_vraie_ecrit_faux(banc):
    """Défaut B : Rutgers écrit pour un fait Harvard ; le verdict reste « écrit faux », le sous-verdict dit si c'est une autre valeur vraie."""
    q = question()
    sans = banc.verdict(q, "William Trager", "educated at", "Harvard University")
    assert sans["verdict"] == "écrit faux" and "faux_valeurs_vraies" not in sans
    v = banc.verdict(q, "William Trager", "educated at", "Harvard University", valeurs_vraies=[RUTGERS])
    assert v["verdict"] == "écrit faux" and v["faux_valeurs_vraies"] == "autre valeur vraie seulement"
    assert v["faux_autres_vraies"] == ["rutgers university"]
    assert banc.verdict(q, "William Trager", "educated at", "Harvard University", valeurs_vraies=[])["faux_valeurs_vraies"] == "vraiment faux"


def test_strict_parmi_les_valeurs_vraies():
    """Le strict ne change pas ; la variante compte bonne la valeur lue qui est une autre valeur vraie."""
    bonne = lambda c: "exact" if c == 1 else ""  # noqa: E731
    faits = [(1, "", 0, True, 1), (2, "", 0, True, 3)]
    r = lecture_stricte(faits, bonne, autre_vraie=lambda c: 7 if c == 2 else None)
    assert r["strict"] == "juste non lu" and r["strict_valeurs_vraies"] == "juste et lu parmi les valeurs vraies" and r["autres_vraies"] == 1
    r = lecture_stricte(faits + [(3, "", 0, True, 3)], bonne, autre_vraie=lambda c: 7 if c == 2 else None)
    assert r["strict_valeurs_vraies"] == "juste ambigu"
    assert "strict_valeurs_vraies" not in lecture_stricte(faits, bonne)
    c = Counter()
    compter_valeurs_vraies({"verdict": "écrit juste", "strict": "juste non lu", "strict_valeurs_vraies": "juste et lu parmi les valeurs vraies",
                            "lien_wikidata": "titre", "valeurs_vraies_connues": True, "autres_valeurs_vraies": 1}, [c])
    assert c["juste non lu → juste et lu parmi les valeurs vraies"] == 1 and c["juste et lu parmi les valeurs vraies"] == 1 and c["juste non lu"] == 1


def test_nomme_la_valeur():
    """Plus strict que la tolérance de « écrit juste » : un nom plus court que la valeur ne suffit jamais ; un alias est exact."""
    assert nomme_la_valeur("lawyer", "american lawyer", True)
    assert nomme_la_valeur("Rutgers University", "rutgers university", True)
    assert not nomme_la_valeur("Harvard University", "university", True)
    assert not nomme_la_valeur("actress", "pakistani television actress", False)
    assert nomme_la_valeur("American", "american", False)
    assert not nomme_la_valeur("Henry III", "henry iv", True)


@pytest.fixture()
def wikidata(tmp_path):
    """Une base Wikidata minuscule au schéma de `wikidata_extraire.construire_base`."""
    chemin = tmp_path / "wd.sqlite"
    db = sqlite3.connect(chemin)
    db.executescript("CREATE TABLE propriete (pid INTEGER PRIMARY KEY, type TEXT, libelle TEXT);"
                     "CREATE TABLE entite (q INTEGER PRIMARY KEY, titre TEXT, homonymie INTEGER);"
                     "CREATE TABLE fait (q INTEGER, pid INTEGER, sorte TEXT, valeur TEXT);"
                     "CREATE TABLE nom (q INTEGER, forme TEXT, sorte TEXT);")
    db.executemany("INSERT INTO propriete VALUES (?, ?, ?)", [(69, "WikibaseItem", "educated at"), (112, "WikibaseItem", "founder"),
                                                             (569, "Time", "date of birth")])
    db.executemany("INSERT INTO entite VALUES (?, ?, ?)", [(2580792, "William Trager", 0), (13371, "Harvard University", 0), (159, "Russia", 0),
                                                         (30, "United States", 0), (1, "American", 1)])
    db.executemany("INSERT INTO fait VALUES (?, ?, ?, ?)", [(2580792, 69, "e", "499451"), (2580792, 69, "e", "13371"),
                                                           (2580792, 569, "t", "1910-03-20T00:00:00Z")])
    db.executemany("INSERT INTO nom VALUES (?, ?, ?)", [(499451, "Rutgers University", "L"), (499451, "Rutgers", "A"), (499451, "RU", "A"),
                                                       (499451, "He", "A"), (13371, "Harvard University", "L"),
                                                       (13371, "Harvard University", "T"), (2580792, "William Trager", "T"),
                                                       (34266, "Russian Empire", "L"), (34266, "Russia", "A"), (159, "Russia", "T"),
                                                       (30, "United States", "L"), (30, "American", "D"), (1, "American", "T")])
    db.commit()
    db.close()
    return ValeursVraies(chemin)


def test_lecture_de_wikidata(wikidata):
    assert wikidata.pid("educated at") == 69 and wikidata.pid("founded by") == 112 and wikidata.pid("date of birth") is None
    assert wikidata.noms(499451) == {"tolerants": ["Rutgers University"], "exacts": ["Rutgers", "RU"]}   # « He » écarté
    assert wikidata.valeurs(2580792, "educated at", sauf=13371) == [{"qid": 499451, "tolerants": ["Rutgers University"], "exacts": ["Rutgers", "RU"]}]
    assert wikidata.valeurs(2580792, "date of birth") is None          # une date : pas de valeurs éléments
    assert wikidata.valeurs(42, "educated at") is None                  # sujet inconnu : le banc ne sait pas
    assert wikidata.qid_du_titre("William Trager") == 2580792
    assert wikidata.noms(34266) == {"tolerants": ["Russian Empire"], "exacts": []}   # « Russia » est le titre d'un autre article
    assert wikidata.noms(30)["exacts"] == ["American"]          # « American » est le titre d'une page d'homonymie : le gentilé reste


def test_relier_2wiki(wikidata):
    q = {"context": [["William Trager", []]], "evidences": [["William Trager", "educated at", "Harvard University"]],
         "evidences_id": [["Q2580792", "educated at", "Q13371"]]}
    assert relier_a_wikidata(q, 0, "William Trager", wikidata) == (2580792, 13371, "evidences_id")
    q["evidences_id"] = []
    assert relier_a_wikidata(q, 0, "William Trager", wikidata) == (2580792, None, "titre")
    assert relier_a_wikidata({"context": []}, 0, "Inconnu", wikidata) == (None, None, "")


def test_valeurs_seulement_si_l_objet_est_confirme(wikidata):
    """Un lien à Wikidata n'est utilisé que si l'objet demandé est parmi les valeurs du sujet (par qid ou par nom)."""
    from mesures.banc_extracteur import autres_valeurs_du_fait
    autres, etat = autres_valeurs_du_fait(wikidata, 2580792, 13371, "educated at", "Harvard University")
    assert etat == "confirmé" and [a["qid"] for a in autres] == [499451]
    autres, etat = autres_valeurs_du_fait(wikidata, 2580792, None, "educated at", "Harvard University")   # sans qid : par le nom
    assert etat == "confirmé" and [a["qid"] for a in autres] == [499451]
    assert autres_valeurs_du_fait(wikidata, 2580792, None, "educated at", "Yale University") == (None, "objet absent de Wikidata")
    assert autres_valeurs_du_fait(wikidata, 2580792, None, "date of birth", "20 March 1910") == (None, "sans valeurs")


def test_banc_wikidata_noms_et_valeurs(wikidata):
    from mesures.banc_wikidata import formes_trouvees, noms_et_valeurs
    faits = [{"titre": "William Trager", "qid_sujet": "Q2580792", "relation": "educated at", "pid": "P69", "sorte": "sujet",
              "objet": {"qid": "Q13371", "libelle": "Harvard University"}, "forme": "Harvard"},
             {"titre": "William Trager", "qid_sujet": "Q2580792", "relation": "educated at", "pid": "P69", "sorte": "sujet",
              "objet": {"qid": "Q499451", "libelle": "Rutgers University"}, "forme": "Rutgers College"}]
    formes = formes_trouvees(faits)
    assert formes[("William Trager", "P69")][499451] == ["Rutgers College"]
    c = noms_et_valeurs(faits[0], wikidata, formes)
    assert c["noms_objet"] == ["Harvard"] and c["valeurs_vraies"][0]["qid"] == 499451
    assert c["valeurs_vraies"][0]["tolerants"] == ["Rutgers University", "Rutgers College"]   # la forme de l'article s'ajoute
    assert noms_et_valeurs({"objet": {"valeur": "1910"}, "forme": "1910"}, wikidata, formes) == {}


def test_banc_musique_present_sous_un_autre_nom(banc):
    """`BancMusique` : l'objet n'est « absent du paragraphe » que si ni son nom ni ses `noms_objet` n'y sont."""
    from mesures.banc_musique import BancMusique
    bm = BancMusique(banc.base)
    bm.banc = banc
    q = question()
    sq = {"triplet": ("Betinho", "occupation", "association football player"), "titre_support": "Betinho", "texte_support": PHRASES[0]}
    assert bm.verdict(q, sq)["verdict"] == "absent du paragraphe"
    assert bm.verdict(q, {**sq, "noms_objet": ["footballer"]})["verdict"] == "écrit juste"
