"""Les tests de F4 (`pilote/code_trous.py`, `code_trous_reseau.py`, `code_trous_mesurer.py`) : un trou de P3 comme tâche du pilote à graphe.

Ce qu'on vérifie, sur des trous réels du dev :
(1) l'état complet d'un trou : la marque est attachée au parent par le rôle du site, les nœuds retirés ne sont pas dans le calque, les noms
    visibles et les littéraux du fichier sont des candidats, chaque décision de démonstration a un candidat juste ;
(2) la forme du squelette calculée depuis la cible est celle que l'index des formes de P2 garde pour le nœud de base ; les candidats de copie
    viennent de fichiers autorisés côté train (jamais d'un fichier de dev ou de test), jamais du trou lui-même ; chaque candidat est relié
    feuille à feuille au squelette ;
(3) l'écriture compacte et le lot : `compacter` puis `Demonstrations.pas` rendent les mêmes lignes, arêtes et candidats ; `assembler` et
    `perte` tournent et la perte baisse en quelques pas sur un petit réseau ;
(4) le squelette interactif joué avec les choix du corrigé rend exactement la cible ; le verdict strict et « sans lettre libre » sont vrais
    quand le squelette et les feuilles sont ceux de la cible.
Les bases `code-*.rkyv` et le jeu `data/jeux/trous/` doivent être là (sautés sinon).
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pilote import code_trous as CT  # noqa: E402

ID_COPIE = "commitpackft:1941:1209:appel"           # print("\n".join(text)) : une feuille de copie, un natif, une variable


@pytest.fixture(scope="module")
def monde():
    if not (CT.RACINE_POC / "data" / "jeux" / "trous" / "index.npy").exists() or not (CT.RACINE_POC / "data" / "takalaya" / "code-stdlib.rkyv").exists():
        pytest.skip("le jeu de trous ou les bases de code manquent")
    return CT.Monde()


@pytest.fixture(scope="module")
def trou(monde):
    for lot in monde.jeu.lots("dev", 512, melanger=False):
        t = next((x for x in lot if x["id"] == ID_COPIE), None)
        if t:
            return t
    pytest.skip("le trou de référence manque")


def test_etat_complet_d_un_trou(monde, trou):
    c = CT.CalqueDeTrou(monde, trou)
    v = monde.vocabulaire
    assert c.marque is not None
    roles = {(s, t, r) for s, t, r, _ in c.aretes}
    assert (c.site_ligne, c.marque, "site") in roles and (c.site_ligne, c.marque, "valeur") in roles
    gids = {n.gid for n in c.noeuds if n.gid is not None}
    for n in trou["ids_base"]:
        assert CT.compose(c.bn, n) not in gids
    valeurs = {c.noeuds[k].valeur for k, _ in c.visibles}
    assert {"print", "text", "textwrap", "self"} <= valeurs
    assert c.litteraux and all(c.noeuds[k].type == "littéral" for k in c.litteraux)
    pas, comptes = CT.pas_du_trou(monde, trou)
    assert [p["phase"] for p in pas] == [1, 2, 3]
    assert all(d["corrects"] for p in pas for d in p["decisions"])
    d1 = pas[0]["decisions"]
    assert v.symboles[d1[0]["sorte"]] == "décision:type" and d1[0]["attendu"] == "appel"
    assert [d["attendu"] for d in pas[1]["decisions"]] == ["print", '"\\n"', "text"][:1] + ["join", '"\\n"', "text"]
    # print (natif) et text (variable) sont visibles ; join et "\n" vont à la copie
    visibles = [d["corrects"][0] < len(d["candidats"]) - 1 for d in pas[1]["decisions"]]
    assert visibles == [True, False, False, True]
    assert [d["attendu"] for d in pas[2]["decisions"]] == ["join", '"\\n"']
    assert comptes["copies"] > 0


def test_forme_du_squelette_et_candidats_de_copie(monde, trou):
    from mesures.couverture_code import formes
    c = CT.CalqueDeTrou(monde, trou)
    sq = CT.squelette_de_la_cible(trou["cible"])
    c.poser_squelette(sq)
    f = c._formes_du_squelette()
    arbre, _ = monde.corpus.arbre_du_noeud(CT.compose(c.bn, trou["trou"]["noeud"]))
    assert formes(arbre)[arbre.racine][0] == f[0]
    for i, fe in ((1, "nom"), (5, "nom")):           # print et text sont connus : ancrage
        sq[i]["feuilles"][0]["valeur"] = sq[i]["feuilles"][0]["cible"]
    comptes = c.ajouter_copies()
    assert comptes["candidats"] > 0
    prep = monde.prep
    for cand in c.copies:
        bn, n = CT.decompose(cand["gid"])
        b = monde.corpus.bases[bn]
        assert n not in set(trou["ids_base"]) or b.nom != trou["base"]
        fi = b.fichier_par_calque.get(b.a.calque_path(n)[-1] if b.a.calque_path(n) else -1)
        if fi is None:
            for cal in b.a.calque_path(n):
                if cal in b.fichier_par_calque:
                    fi = b.fichier_par_calque[cal]
                    break
        assert fi is not None
        assert prep[b.nom]["autorise"][fi] and (prep[b.nom]["cote"][fi] == 0 or (b.nom == trou["base"] and fi == trou["fichier"]))
        assert len(cand["paires"]) >= 1 and all(c.noeuds[l].ligne[CT.C_GENRE] == CT.G_COPIE for _, _, l in cand["paires"])
    d3 = CT.decisions_de_copie(c, monde.vocabulaire)
    assert [d["attendu"] for d in d3] == ["join", '"\\n"']
    assert any(d["corrects"][0] < len(d["candidats"]) - 1 for d in d3)       # au moins une des deux feuilles est copiable


def test_compacter_et_lot(monde, trou):
    import torch
    from pilote.code_trous_reseau import Demonstrations, assembler, construire
    pas, _ = CT.pas_du_trou(monde, trou)
    z = CT.compacter([(0, pas)])
    assert len(z["phases"]) == 3
    for i, p in enumerate(pas):
        q = Demonstrations.pas(z, i)
        assert np.array_equal(q["lignes"], p["lignes"]) and np.array_equal(q["aretes"], p["aretes"])
        assert len(q["decisions"]) == len(p["decisions"])
        for (d, c), d0 in zip(q["decisions"], p["decisions"]):
            assert (d[0], d[1], d[2]) == (d0["sorte"], d0["contexte"], d0["noeud"])
            assert [tuple(x[:3]) for x in c.tolist()] == [tuple(x) for x in d0["candidats"]]
            assert set(np.flatnonzero(c[:, 3]).tolist()) == set(d0["corrects"])
    v = monde.vocabulaire
    r = construire(len(v), monde.jetons.taille, len(v.roles_d_arete), "g04m")
    torch.manual_seed(0)
    liste = [Demonstrations.pas(z, i) for i in range(3)]
    lot = assembler(liste, "cpu", len(v.roles_d_arete) - 1)
    opt = torch.optim.AdamW(r.parameters(), lr=3e-3)
    perte0, bilan = r.perte(lot)
    assert bilan["décisions"] == sum(len(p["decisions"]) for p in pas)
    for _ in range(12):
        perte, _ = r.perte(lot)
        opt.zero_grad()
        perte.backward()
        opt.step()
    assert float(perte) < float(perte0)


def test_squelette_interactif_et_verdict(monde, trou):
    from pilote.code_trous_mesurer import comparer_squelettes, squelette_interactif, verdict
    c = CT.CalqueDeTrou(monde, trou)
    v, regles = monde.vocabulaire, monde.regles
    attendu = CT.decisions_du_squelette(regles, v, trou["trou"]["rôle"], c.marque, CT.squelette_de_la_cible(trou["cible"]))
    g = squelette_interactif(regles, v, trou["trou"]["rôle"], c.marque)
    d = next(g)
    k_d = 0
    try:
        while True:
            assert d[0] == attendu[k_d]["sorte"] and d[3] == attendu[k_d]["candidats"]
            k_d += 1
            d = g.send(attendu[k_d - 1]["corrects"][0])
    except StopIteration as fin:
        sq = fin.value
    assert k_d == len(attendu)
    juste, strict = comparer_squelettes(sq, trou["cible"], regles)
    assert juste and strict
    for n, nc in zip(sq, trou["cible"]):
        for fe, fc in zip(n["feuilles"], nc["feuilles"]):
            fe["valeur"] = fc["valeur"]
    vd = verdict(sq, trou["cible"], True, True)
    assert vd["strict"] and vd["sans lettre libre"] and vd["feuilles justes"] == 4
    sq[3]["feuilles"][0]["valeur"] = None                                     # join non trouvé : ni strict ni sans lettre libre
    vd = verdict(sq, trou["cible"], True, True)
    assert not vd["strict"] and not vd["sans lettre libre"] and vd["par origine"]["import"] == [1, 0]
