"""Tests du corrigé V2 par alignement Wikidata (poc/jeux/wikidata_aligner.py, PLAN-INTELLECT §8.12).

Une petite base SQLite au schéma de `wikidata_extraire.construire_base` : Xawery Żuławski (Q8061542), Varsovie (Q270), la Pologne
(Q36, gentilé « Polish »), Małgorzata Braunek (Q263234, absente du texte), Andrzej Żuławski (Q55303, père), l'université de Varsovie
(Q221645). Les cas : un lieu de naissance trouvé, une date au jour, un pays par son gentilé, une mère absente hors du corrigé, « Warsaw »
dans « University of Warsaw » qui n'est pas l'objet, un négatif entre deux entités résolues sans fait, les partages.
"""

import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from jeux.wikidata_aligner import (Fiches, aligner_article, date_concorde, decouper_paragraphes, decouper_phrases,  # noqa: E402
                                   lire_quantite, motifs_de, nombres_du_texte, occurrences, partage_de)


def base_de_test(chemin: Path) -> Path:
    db = sqlite3.connect(chemin)
    db.executescript("CREATE TABLE propriete (pid INTEGER PRIMARY KEY, type TEXT, libelle TEXT);"
                     "CREATE TABLE entite (q INTEGER PRIMARY KEY, titre TEXT, homonymie INTEGER);"
                     "CREATE TABLE fait (q INTEGER, pid INTEGER, sorte TEXT, valeur TEXT);"
                     "CREATE TABLE nom (q INTEGER, forme TEXT, sorte TEXT);"
                     "CREATE TABLE titre_unique (forme TEXT PRIMARY KEY, q INTEGER) WITHOUT ROWID;")
    db.executemany("INSERT INTO propriete VALUES (?, ?, ?)", [(19, "WikibaseItem", "place of birth"), (569, "Time", "date of birth"),
                                                             (27, "WikibaseItem", "country of citizenship"), (25, "WikibaseItem", "mother"),
                                                             (22, "WikibaseItem", "father"), (31, "WikibaseItem", "instance of"),
                                                             (21, "WikibaseItem", "sex or gender"), (69, "WikibaseItem", "educated at"),
                                                             (1082, "Quantity", "population"), (17, "WikibaseItem", "country")])
    faits = [(8061542, 19, "e", "270"), (8061542, 569, "t", "1971-12-22T00:00:00Z"), (8061542, 27, "e", "36"),
             (8061542, 25, "e", "263234"), (8061542, 22, "e", "55303"), (8061542, 31, "e", "5"), (8061542, 21, "e", "6581097"),
             (270, 17, "e", "36"), (270, 1082, "q", "+1863056"), (221645, 17, "e", "36")]
    db.executemany("INSERT INTO fait VALUES (?, ?, ?, ?)", faits)
    noms = [(8061542, "Xawery Żuławski", "L"), (8061542, "Xawery Żuławski", "T"), (270, "Warsaw", "L"), (270, "Warszawa", "A"),
            (270, "Warsaw", "T"), (36, "Poland", "L"), (36, "Polish", "D"), (36, "Poland", "T"), (263234, "Małgorzata Braunek", "L"),
            (55303, "Andrzej Żuławski", "L"), (5, "human", "L"), (6581097, "male", "L"), (221645, "University of Warsaw", "L"),
            (221645, "University of Warsaw", "T")]
    db.executemany("INSERT INTO nom VALUES (?, ?, ?)", noms)
    db.executemany("INSERT INTO entite VALUES (?, ?, 0)", [(8061542, "Xawery Żuławski"), (270, "Warsaw"), (36, "Poland"),
                                                         (221645, "University of Warsaw")])
    db.executemany("INSERT INTO titre_unique VALUES (?, ?)", [("University of Warsaw", 221645), ("Kraków", 31487)])
    db.commit()
    db.close()
    return chemin


TEXTE = ("Xawery Żuławski (born 22 December 1971 in Warsaw) is a Polish film director.  In 1995 he graduated from the University of "
         "Warsaw. He is the son of director Andrzej Żuławski. He later moved to Kraków.")


def test_decoupages():
    assert decouper_paragraphes("Un paragraphe assez long pour compter.  History  Un autre paragraphe assez long, lui aussi.") == \
        [(0, 38), (49, 91)]
    assert decouper_phrases("Dr. Smith was born in 1950. He died in St. Louis. J. R. R. Tolkien wrote.") == [(0, 27), (28, 49), (50, 73)]
    assert occurrences("Born in Warsaw. Warsawian", "Warsaw") == [(8, 14)]
    assert occurrences("Film director and film director", "film director") == [(0, 13), (18, 31)]
    assert occurrences("George Bush and a bush", "Bush") == [(7, 11)]


def test_valeurs():
    assert date_concorde("d:1971-12-22", (1971, 12, 22), False) == "jour"
    assert date_concorde("d:1971-00-00", (1971, 12, 22), False) is None
    assert date_concorde("d:1971-00-00", (1971, 12, 22), True) == "annee"
    assert date_concorde("d:1971-00-00", (1971, 1, 1), False) is None
    assert date_concorde("d:1971-03-00", (1971, 1, 1), False) == "mois"
    assert date_concorde("d:1972-12-22", (1971, 12, 22), True) is None
    assert lire_quantite("+11825551") == 11825551 and lire_quantite("+3") is None and lire_quantite("+2.5") == 2.5
    assert list(nombres_du_texte("11,825,551 inhabitants in 2021")) == [11825551, 2021]
    assert motifs_de("Campbell is a city in Santa Clara County", 22) == ["N_preposition"]
    assert motifs_de("It is an oil painting by Titian", 25) == ["oeuvre_by"]


def test_aligner_article(tmp_path):
    fiches = Fiches(base_de_test(tmp_path / "wd.sqlite"))
    r = aligner_article("Xawery Żuławski", 8061542, TEXTE, fiches)
    par_relation = {x["relation"]: x for x in r["faits"] if x["sorte"] == "sujet"}
    assert par_relation["place of birth"]["forme"] == "Warsaw" and par_relation["place of birth"]["position"] == {"debut": 42, "fin": 48}
    assert par_relation["date of birth"]["forme"] == "22 December 1971" and par_relation["date of birth"]["precision_ecrite"] == "jour"
    assert par_relation["country of citizenship"]["forme"] == "Polish"
    assert par_relation["father"]["forme"] == "Andrzej Żuławski" and par_relation["father"]["sujet_dans_la_phrase"] == "pronom"
    assert "mother" not in par_relation                      # Małgorzata Braunek n'est pas écrite
    # « Warsaw » dans « University of Warsaw » n'est pas Varsovie : une seule mention de Q270
    assert all(not (x["objet"].get("qid") == "Q270" and x["paragraphe"] == 1) for x in r["faits"])
    # un fait entre tiers : l'université (titre unique) et la Pologne ? pas dans la même phrase → rien ; négatif sujet ↔ Kraków
    negatifs = {(n["a"]["qid"], n["b"]["qid"]) for n in r["negatifs"]}
    assert ("Q8061542", "Q221645") in negatifs and ("Q8061542", "Q31487") in negatifs
    assert ("Q8061542", "Q270") not in negatifs              # un fait existe
    p0 = r["paragraphes"][0]
    assert p0["entites"][0] == {"nom": "Xawery Żuławski", "genre": "titre", "qid": "Q8061542"}
    assert any(f[1] == "place of birth" and f[7] == "P19" for f in p0["faits"])
    assert p0["texte"].startswith("Xawery") and p0["negatifs_explicites"] is True


def test_faits_entre_tiers(tmp_path):
    fiches = Fiches(base_de_test(tmp_path / "wd.sqlite"))
    texte = "Xawery Żuławski is a director. He was born in Warsaw, the capital of Poland."
    r = aligner_article("Xawery Żuławski", 8061542, texte, fiches)
    tiers = [x for x in r["faits"] if x["sorte"] == "tiers"]
    assert [(x["sujet_tiers"]["qid"], x["relation"], x["objet"]["qid"]) for x in tiers] == [("Q270", "country", "Q36")]


def test_partage():
    assert partage_de("Xawery Żuławski", {"Xawery Żuławski"}) == "eval-externes"
    comptes = {"train": 0, "dev": 0, "test": 0}
    for i in range(20000):
        comptes[partage_de(f"Article {i}", set())] += 1
    assert 150 < comptes["dev"] < 250 and 150 < comptes["test"] < 250


def test_filtres():
    from jeux.wikidata_aligner import garder, garder_negatif

    def fait(pid, phrase, objet, sujet="nom", sorte="sujet", tiers=None):
        d = phrase.index(objet)
        x = {"pid": pid, "phrase": phrase, "position": {"debut": d, "fin": d + len(objet)}, "sorte": sorte, "sujet_dans_la_phrase": sujet}
        if tiers:
            t = phrase.index(tiers)
            x["sujet_tiers"] = {"debut": t, "fin": t + len(tiers)}
        return x
    assert garder(fait("P19", "He was born in Warsaw.", "Warsaw", "pronom"))
    assert not garder(fait("P20", "Simic-Mitrovic was born in Belgrade.", "Belgrade"))
    assert not garder(fait("P19", "Warsaw is the capital of Poland.", "Warsaw", "aucun"))
    assert garder(fait("P106", "Ben Smith is an English professional squash player.", "squash player"))
    assert not garder(fait("P106", "He has helped numerous Karateka through his training.", "Karateka", "pronom"))
    assert not garder(fait("P54", "He played in a 4–1 loss against RB Leipzig.", "RB Leipzig", "pronom"))
    assert garder(fait("P17", "He was born and raised in Chennai, Tamil Nadu, India.", "India", "tiers", "tiers", "Tamil Nadu"))
    assert not garder(fait("P495", "Mantic Ritual is an American thrash metal band.", "American", "tiers", "tiers", "thrash metal"))
    assert garder_negatif({"a": {"qid": "Q1", "nom": "Cullen Landis"}}) and not garder_negatif({"a": {"qid": "Q2", "sujet": True}})


def test_filtres_de_la_deuxieme_vague():
    from jeux.wikidata_aligner import garder

    def fait(pid, phrase, objet):
        d = phrase.index(objet)
        return {"pid": pid, "phrase": phrase, "position": {"debut": d, "fin": d + len(objet)}, "sorte": "sujet", "sujet_dans_la_phrase": "nom"}
    assert not garder(fait("P108", "George proceeded to Stanford University where she earned her Ph.D.", "Stanford University"))
    assert garder(fait("P108", "Cook was an associate professor at the University of Texas at Austin.", "University of Texas at Austin"))
    assert not garder(fait("P495", "The Sons of Odin is a 2006 EP by the American heavy metal band Manowar.", "American"))
    assert garder(fait("P495", "María Belén is a Mexican children's telenovela.", "Mexican"))
