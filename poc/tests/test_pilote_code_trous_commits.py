"""Les tests de P3-b, pas 3 (`pilote/code_trous_commits.py`) : le modèle de trous sur les vrais commits, le bon endroit donné.

Ce qu'on vérifie sur des fichiers réels de CommitPackFT (dev, ≤ 40 opérations) :
(1) chaque trou est posé dans le fichier d'AVANT de la base `code-commitpackft` : ses nœuds retirés sont des ids de cette base, son parent aussi,
    et la cible porte chaque valeur neuve à l'indice annoncé ;
(2) le calque de travail du trou se construit, sans les nœuds retirés ;
(3) le compte : un résultat qui écrit exactement la cible produit toutes ses valeurs à leur place ; un squelette faux n'en produit aucune.
"""

from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pilote import code_trous_commits as C  # noqa: E402
from pilote import code_trous_formes as F  # noqa: E402


@pytest.fixture(scope="module")
def monde():
    racine = F.RACINE_POC / "data"
    if not (racine / "takalaya" / "code-commitpackft.rkyv").exists() or not F.SITES.exists() or not (racine / "jeux" / "code").exists():
        pytest.skip("les bases de code, la table des sites ou les commits manquent")
    m = F.monde_p3b()
    m.jeu = C.JeuAvecTables(m.jeu)
    return m


def test_trous_des_commits(monde):
    from pilote.code_commits import paquets_de_commitpackft
    paquets = [p for p in paquets_de_commitpackft({"dev"}, 40, limite=40) if p["chemin"].endswith(".py")]
    b = monde.corpus.par_nom["commitpackft"]
    par_numero = {f["numero"]: i for i, f in enumerate(b.fichiers)}
    trous, stats = [], Counter()
    for p in paquets:
        fi = par_numero.get(p["numero"])
        if fi is None:
            continue
        trous += C.trous_d_un_fichier(monde, "commitpackft", fi, p, stats)
        if len(trous) >= 8:
            break
    assert trous, stats
    for t in trous:
        feuilles = [fe for n in t["cible"] for fe in n["feuilles"]]
        for i, val, _ in t["valeurs"]:
            assert feuilles[i]["valeur"] == val and feuilles[i]["origine"] == "neuve"
        assert t["nature"] in ("remplacement", "insertion") and (t["nature"] == "insertion") == (not t["ids_base"])
        c = F.calque_formes(monde, t)
        gids = {n.gid for n in c.noeuds if n.gid is not None}
        from pilote.code_trous import compose
        assert all(compose(c.bn, x) not in gids for x in t["ids_base"])
        # un résultat qui écrit la cible : tout est produit ; un squelette faux : rien
        sq = [{"feuilles": [{"clé": fe["clé"], "valeur": fe["valeur"]} for fe in n["feuilles"]]} for n in t["cible"]]
        bon = C.compter(t, {"squelette": sq, "squelette juste": True, "verdicts": {"modèle": {"strict": True}}})
        assert all(v["à sa place"] and v["écrite"] for v in bon["valeurs"])
        faux = C.compter(t, {"squelette": sq, "squelette juste": False, "verdicts": {}})
        assert not any(v["à sa place"] for v in faux["valeurs"])
