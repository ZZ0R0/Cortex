"""La base de connaissance de code (PLAN-INTELLIGENCE P2) sur une mini-base construite par le test.

Deux bases écrites par `connaissance.ingerer.ecrire_base`, comme les vraies : une « stdlib » faite des vrais fichiers `logging/__init__.py`,
`os.py`, `posixpath.py` et `genericpath.py` de l'interpréteur, et un « commitpackft » de deux fichiers qui appellent `logging.getLogger`.
On vérifie la résolution de `logging.getLogger` et de `os.path.join` (os lie `path` par `import posixpath as path`), la recherche par
mot, une forme proche, et que les formes relues dans la base sont celles de l'index (donc celles de M1).
"""

from __future__ import annotations

import pytest

from connaissance.ingerer import ecrire_base, mots_de
from connaissance.sources import STDLIB

takalaya = pytest.importorskip("takalaya")

A = "import logging\n\nlog = logging.getLogger(__name__)\n\n\ndef f(x):\n    return x + 1\n"
B = "import logging\n\nlogger = logging.getLogger(name)\nprint(logger)\n"


@pytest.fixture(scope="module")
def corpus(tmp_path_factory):
    from connaissance.recherche import Corpus
    dossier = tmp_path_factory.mktemp("bases")
    stdlib = {f"stdlib/{r}": str(STDLIB / r) for r in ("logging/__init__.py", "os.py", "posixpath.py", "genericpath.py")}
    ecrire_base("stdlib", [{"nom": "stdlib", "modules": "stdlib", "sources": stdlib, "talons": [], "meta": {}, "depuis_disque": True}],
                dossier / "code-stdlib.rkyv", ouvriers=1, journal=lambda s: None)
    depot = {"nom": "moi__essai", "modules": "moi__essai", "sources": {"moi__essai/a.py": A, "moi__essai/b.py": B}, "talons": [],
             "meta": {"moi__essai/a.py": {"numero": 1}, "moi__essai/b.py": {"numero": 2}}}
    ecrire_base("commitpackft", [depot], dossier / "code-commitpackft.rkyv", ouvriers=1, journal=lambda s: None)
    return Corpus(["stdlib", "commitpackft"], dossier=dossier)


def test_mots_d_un_nom():
    assert mots_de("getLogger") == ["get", "logger", "getlogger"]
    assert mots_de("setup_logging") == ["setup", "logging", "setup_logging"]
    assert mots_de("logging.handlers") == ["logging", "handlers", "logging.handlers"]


def test_logging_getlogger(corpus):
    gid = corpus.resoudre_import("logging", "getLogger")
    d = corpus.decrire(gid)
    assert (d["base"], d["type"], d["nom"]) == ("stdlib", "fonction", "getLogger")
    assert d["fichier"] == "stdlib:stdlib/logging/__init__.py"
    assert corpus.resoudre_import("logging", "pas_un_nom") is None


def test_os_path_join(corpus):
    d = corpus.decrire(corpus.resoudre_import("os.path", "join"))
    assert (d["type"], d["nom"], d["fichier"]) == ("fonction", "join", "stdlib:stdlib/posixpath.py")
    assert corpus.decrire(corpus.resoudre_import("os", "path"))["nom"] == "posixpath.py"


def test_chercher_logging(corpus):
    trouves = corpus.chercher("logging", "stdlib")
    assert trouves[0]["nom"] == "logging" and trouves[0]["priorité"] == 0
    assert corpus.decrire(trouves[0]["noeud"])["type"] == "fichier"
    dans_le_depot = corpus.chercher("logger", "commitpackft")
    assert any(t["nom"] == "logger" for t in dans_le_depot)


def _appel_getlogger(corpus, chemin):
    b = corpus.par_nom["commitpackft"]
    fichier = next(f for f in b.fichiers if f["chemin"] == chemin)
    for n in b.a.calque_members(fichier["calque"], None):
        if b.type_de(n) == "affectation":
            for role, enfant in b.a.parts(n):
                if b.type_de(enfant) == "appel":
                    return (b.numero << 40) | enfant
    raise AssertionError("appel introuvable")


def test_forme_proche(corpus):
    appel_a = _appel_getlogger(corpus, "moi__essai/a.py")        # logging.getLogger(__name__)
    appel_b = _appel_getlogger(corpus, "moi__essai/b.py")        # logging.getLogger(name)
    proches = corpus.formes_proches(appel_a, changements_max=2)
    assert proches[0]["noeud"] == appel_b and proches[0]["changements"] == 1 and proches[0]["sorte"] == "s"
    assert any(p["noeud"] == appel_b for p in corpus.formes_proches(appel_a, ancree=True))
    assert corpus.formes_proches(appel_a, changements_max=0) == []


def test_formes_relues_dans_la_base_egales_a_l_index(corpus):
    """La forme d'un nœud relue dans la base (`requetes_du_noeud`) est la clé que l'ingestion a écrite pour lui (depuis l'analyseur)."""
    import numpy as np
    from connaissance.ingerer import cle
    b = corpus.par_nom["stdlib"]
    noeuds, formes_ = np.asarray(b.index["noeuds_formes"]), np.asarray(b.index["formes"])
    echantillon = sorted(set(noeuds.tolist()))[::97][:200]
    accord = 0
    for n in echantillon:
        requetes = corpus.requetes_du_noeud((b.numero << 40) | n)
        cles = {int(cle((s, f, len(v)))) for s, f, v in requetes}
        if requetes and cles <= set(formes_[noeuds == n].tolist()):
            accord += 1
    assert accord >= 0.97 * len(echantillon)


def test_categorie_apres_p2():
    """L'ordre des catégories de M1 après P2 : (b+) juste après (b), (c4) juste après (c3) ; la base Cortex ne compte que dans la
    variante « + cortex »."""
    from mesures.couverture_corpus import categorie
    base = {"cat": None, "c": None, "c_ancrée": None, "repli": "f", "b+": None, "lib": False, "lib_ancrée": False, "cortex": False,
            "cortex_ancrée": False}
    assert categorie(base) == "f"
    assert categorie({**base, "b+": "bibliothèque", "c": 3}) == "b+"
    assert categorie({**base, "b+": "bibliothèque", "c": 3}, "M1") == "c3"
    assert categorie({**base, "lib": True}) == "c4" and categorie({**base, "lib": True}, ancree=True) == "f"
    assert categorie({**base, "b+": "cortex"}) == "f" and categorie({**base, "b+": "cortex"}, "+ cortex") == "b+"
    assert categorie({**base, "cat": "a1", "b+": "bibliothèque"}) == "a1"
