"""Tests de l'extraction Wikidata (poc/jeux/wikidata_extraire.py, PLAN-INTELLECT §8.12 étapes 1 et 2) et du téléchargement par morceaux.

Les cas : un n-uplet SQL avec apostrophes échappées, une chaîne N-Triples en \\uXXXX, un morceau du dump (un fait gardé, un fait d'un
élément sans article écarté, un identifiant externe écarté, un libellé anglais, un alias « mul », un libellé allemand écarté), la coupe
en morceaux à une fin de ligne, le titre relié directement ou par une redirection, la base construite depuis deux morceaux.
"""

import gzip
import io
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from jeux.telecharger import morceaux_a_faire  # noqa: E402
from jeux.wikidata_extraire import (chaine_nt, construire_base, lire_morceau, morceaux_du_flux, proprietes_gardees,  # noqa: E402
                                    relier_titre, valeur_objet, valeurs_sql)

E = "<http://www.wikidata.org/entity/"
MORCEAU = (f'{E}Q23> <http://www.wikidata.org/prop/direct/P569> "1732-02-22T00:00:00Z"^^<http://www.w3.org/2001/XMLSchema#dateTime> .\n'
           f'{E}Q23> <http://www.wikidata.org/prop/direct/P19> {E}Q494413> .\n'
           f'{E}Q23> <http://www.wikidata.org/prop/direct/P214> "31432428" .\n'
           f'{E}Q99> <http://www.wikidata.org/prop/direct/P19> {E}Q1> .\n'
           f'{E}Q23> <http://www.w3.org/2000/01/rdf-schema#label> "George Washington"@en .\n'
           f'{E}Q23> <http://www.w3.org/2004/02/skos/core#altLabel> "Washington"@mul .\n'
           f'{E}Q31> <http://www.w3.org/2000/01/rdf-schema#label> "K\\u00F6nigreich Belgien"@de .\n'
           f'{E}Q31> <http://www.wikidata.org/prop/direct/P1082> "+11825551"^^<http://www.w3.org/2001/XMLSchema#decimal> .\n').encode()
SORTES = {569: "t", 19: "e", 1082: "q"}


def test_sql_et_nt():
    assert valeurs_sql("(12,'wikibase_item','Q6199',NULL),") == [12, "wikibase_item", "Q6199", None]
    assert valeurs_sql(r"(5,0,'Rock_\'n\'_roll',1)") == [5, 0, "Rock_'n'_roll", 1]
    assert chaine_nt(b"K\\u00F6nigreich Belgien") == "Königreich Belgien"
    assert chaine_nt(b'say \\"hi\\"') == 'say "hi"'
    assert chaine_nt(b"\\U0001F1E7") == "\U0001F1E7"
    assert valeur_objet(b'"Royaume de Belgique"@fr', "m") == "fr:Royaume de Belgique"
    assert valeur_objet(b"<http://www.wikidata.org/.well-known/genid/abc>", "e") is None


def test_lire_morceau():
    faits, noms, comptes = lire_morceau(MORCEAU, lambda q: q in (23, 31), SORTES)
    assert faits == ["23\t569\tt\t1732-02-22T00:00:00Z", "23\t19\te\t494413", "31\t1082\tq\t+11825551"]
    assert noms == ["23\tL\ten\tGeorge Washington", "23\tA\tmul\tWashington"]
    assert comptes["faits_dump"] == 5 and comptes["faits_gardes"] == 3


def test_morceaux_du_flux():
    assert list(morceaux_du_flux(io.BytesIO(b"a\nbb\ncc\n"), 4)) == [(0, b"a\n"), (1, b"bb\ncc\n")]
    assert list(morceaux_du_flux(io.BytesIO(b"a\nbb\ncc"), 4)) == [(0, b"a\n"), (1, b"bb\n"), (2, b"cc")]
    assert morceaux_a_faire(300, 128, {1}) == [(0, 0, 127), (2, 256, 299)]


def test_relier_titre():
    numeros = {"Anarchism": 12, "Foo_(band)": 7, "Foo_(American_band)": 8, "Vide": 9}
    assert relier_titre("Anarchism", numeros, {7}, {12: 6199, 8: 42}, {7: "Foo_(American_band)"}) == (6199, "direct")
    assert relier_titre("Foo (band)", numeros, {7}, {12: 6199, 8: 42}, {7: "Foo_(American_band)"}) == (42, "redirection")
    assert relier_titre("Vide", numeros, {7}, {12: 6199, 8: 42}, {}) == (None, "page_sans_element")
    assert relier_titre("Disparu", numeros, {7}, {}, {}) == (None, "aucun")


def test_construire_base(tmp_path):
    extrait = tmp_path / "extrait"
    (extrait / "dump").mkdir(parents=True)
    (extrait / "proprietes.tsv").write_text("P19\tWikibaseItem\tplace of birth\nP569\tTime\tdate of birth\n"
                                            "P910\tWikibaseItem\ttopic's main category\nP1549\tMonolingualtext\tdemonym\n", encoding="utf-8")
    (extrait / "enwiki_q.tsv").write_text("23\tGeorge Washington\t0\n494413\tWestmoreland County, Virginia\t0\n", encoding="utf-8")
    with gzip.open(extrait / "dump" / "faits-000000.tsv.gz", "wt", encoding="utf-8") as f:
        f.write("23\t19\te\t494413\n23\t569\tt\t1732-02-22T00:00:00Z\n23\t910\te\t7\n494413\t1549\tm\ten:Westmorelander\n")
    with gzip.open(extrait / "dump" / "libelles-000000.tsv.gz", "wt", encoding="utf-8") as f:
        f.write("23\tL\ten\tGeorge Washington\n494413\tL\ten\tWestmoreland County\n555\tL\ten\tinutile\n7\tL\ten\tCategory:X\n")
    stats = construire_base(extrait, tmp_path / "wd.sqlite")
    db = sqlite3.connect(tmp_path / "wd.sqlite")
    assert stats["faits"] == 3                                  # P910 (propriété de service) écartée
    assert sorted(db.execute("SELECT forme, sorte FROM nom WHERE q = 494413")) == [
        ("Westmoreland County", "L"), ("Westmoreland County, Virginia", "T"), ("Westmorelander", "D")]
    assert db.execute("SELECT COUNT(*) FROM nom WHERE q = 555").fetchone()[0] == 0   # ni sujet ni objet : pas gardé
    assert dict(db.execute("SELECT forme, q FROM titre_unique")) == {"George Washington": 23, "Westmoreland County, Virginia": 494413}
    assert 910 not in proprietes_gardees({910: ("WikibaseItem", "topic's main category")})


def test_remplir_case():
    from jeux.wikidata_extraire import remplir_case
    flux = io.BytesIO(b"a\nbb\ncc\n")
    tampon = bytearray(16)
    longueur, reste, fini = remplir_case(flux, memoryview(tampon), b"", 4)
    assert (bytes(tampon[:longueur]), reste, fini) == (b"a\n", b"bb", False)
    longueur, reste, fini = remplir_case(flux, memoryview(tampon), reste, 4)
    assert (bytes(tampon[:longueur]), reste, fini) == (b"bb\ncc\n", b"", False)
