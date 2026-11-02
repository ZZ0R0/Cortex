"""Les tests de P3-b (`pilote/code_trous_formes.py`) : la copie de forme comme action du pilote sur les trous.

Ce qu'on vérifie, sur des trous réels du dev :
(1) le plafond : la forme calculée depuis la cible d'un trou est celle de son nœud dans le fichier réanalysé ; les candidats de forme du
    fichier excluent le sous-arbre retiré et ses ancêtres (ils contiennent le texte retiré) ; la table des sites est rangée par fréquence ;
(2) l'action : la démonstration commence par la décision « forme » ; quand la forme du corrigé est proposée, c'est le seul candidat juste
    et le pas 1 n'a pas d'autre décision ; sinon ⟨construire⟩ est juste et les décisions de F4 suivent ; la forme choisie est reliée nœud à
    nœud au squelette (`même_forme`) ; la forme pointée posée comme squelette donne exactement la cible (feuilles mises à part) ;
(3) le réseau à six genres apprend sur ces pas (la perte baisse) et la boucle fermée tourne sur un trou.
Les bases `code-*.rkyv`, le jeu `data/jeux/trous/` et la table des sites doivent être là (sautés sinon).
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pilote import code_trous_formes as F  # noqa: E402

ID_COPIE = "commitpackft:1941:1209:appel"           # print("\n".join(text)) : 6 nœuds


@pytest.fixture(scope="module")
def monde():
    racine = F.RACINE_POC / "data"
    if not (racine / "jeux" / "trous" / "index.npy").exists() or not (racine / "takalaya" / "code-stdlib.rkyv").exists() or not F.SITES.exists():
        pytest.skip("le jeu de trous, les bases de code ou la table des sites manquent")
    return F.monde_p3b()


@pytest.fixture(scope="module")
def trous(monde):
    sortie = []
    for lot in monde.jeu.lots("dev", 512, melanger=False):
        sortie += lot
        if len(sortie) >= 1024:
            break
    return sortie


def test_plafond_forme_et_exclusions(monde, trous):
    t = next(x for x in trous if x["id"] == ID_COPIE)
    ff = monde.fichiers(t["base"], t["fichier"])
    forme = F.formes_de_cible(t["cible"])[0]
    racine, exclus = ff.exclus_du_trou(t["trou"]["début"], t["trou"]["fin"], t["trou"]["type"])
    assert racine is not None
    assert next(fo for x, fo, *_ in ff.noeuds if x == racine) == forme
    # le sous-arbre retiré (6 nœuds) et ses ancêtres jusqu'au fichier sont exclus
    N = ff.arbre.noeuds
    assert len([x for x in exclus if ff.taille.get(x, 0) <= 6 and N[x].debut >= t["trou"]["début"] and N[x].fin <= t["trou"]["fin"]]) == 6
    p = N[racine].parent
    while p is not None:
        assert p in exclus
        p = N[p].parent
    cands = F.candidats_de_forme(t, ff, monde.table_des_sites, monde.regles)
    assert all(c["x"] not in exclus for c in cands if c["x"] is not None)
    assert len({c["forme"] for c in cands}) == len(cands)
    top = monde.table_des_sites.top(F.cle_de_site("instruction_expression", "valeur"), 8)
    assert top and all(a[1] >= b[1] for a, b in zip(top, top[1:]))
    # sur 1 024 trous : la forme calculée depuis la cible est toujours celle du fichier réanalysé
    for t in trous[:200]:
        r = F.plafond_d_un_trou(monde, monde.table_des_sites, monde.fichiers, t)
        assert r["contrôle"], t["id"]


def test_action_de_forme_dans_les_pas(monde, trous):
    v = monde.vocabulaire
    vus = {"forme": 0, "construire": 0}
    for t in trous[:120]:
        pas, comptes = F.pas_du_trou_formes(monde, t)
        d0 = pas[0]["decisions"][0]
        assert d0["sorte"] == v.id("décision:forme")
        construire = len(d0["candidats"]) - 1
        assert d0["candidats"][construire][1] == v.id(F.CONSTRUIRE)
        if comptes["forme juste"]:
            vus["forme"] += 1
            assert construire not in d0["corrects"] and len(pas[0]["decisions"]) == 1
            # la forme juste, posée comme squelette, a les types, rôles, attributs, enfants et clés de feuilles de la cible
            ff = monde.fichiers(t["base"], t["fichier"])
            cands = F.candidats_de_forme(t, ff, monde.table_des_sites, monde.regles)
            sq = F.squelette_de_forme(cands[d0["corrects"][0]]["squelette"], t["trou"]["rôle"])
            assert [(n["type"], n["rôle"], n["attributs"], n["enfants"], [f["clé"] for f in n["feuilles"]]) for n in sq] == \
                   [(n["type"], n["rôle"], n["attributs"], n["enfants"], [f["clé"] for f in n["feuilles"]]) for n in t["cible"]]
            # la forme choisie est reliée au squelette aux pas 2 et 3
            if len(pas) > 1:
                aretes = pas[1]["aretes"]
                assert (aretes[:, 2] == v.arete("même_forme")).sum() == len(t["cible"])
        else:
            vus["construire"] += 1
            assert d0["corrects"] == [construire] and len(pas[0]["decisions"]) > 1
        assert all(d["corrects"] for p in pas for d in p["decisions"])
    assert vus["forme"] > 0 and vus["construire"] > 0


def test_reseau_six_genres_et_boucle_fermee(monde, trous):
    import json
    import random
    import numpy as np
    import torch
    from pilote.code_trous import compacter
    from pilote.code_trous_reseau import Demonstrations, assembler, construire
    voc = json.loads((F.DOSSIER_P3B / "vocabulaire.json").read_text(encoding="utf-8"))
    roles = ["<inconnu>"] + [s for s in voc["symboles"] if s.startswith("arête:")]
    assert voc["symboles"] == monde.vocabulaire.symboles and voc["genres"] == F.GENRES_P3B
    torch.manual_seed(0)
    r = construire(len(voc["symboles"]), voc["jetons"], len(roles), "g04m", genres=F.GENRES_P3B)
    pas = []
    for t in trous[:24]:
        pas.append((t["numéro"], F.pas_du_trou_formes(monde, t)[0]))
    z = compacter(pas)
    tous = [Demonstrations.pas(z, i) for i in range(len(z["phases"]))]
    assert max(int(p["lignes"][:, 0].max()) for p in tous) == F.G_FORME
    opt = torch.optim.AdamW(r.parameters(), lr=3e-3)
    pertes = []
    for k in range(25):
        random.Random(k).shuffle(tous)
        perte, _ = r.perte(assembler(tous[:16], "cpu", len(roles) - 1))
        opt.zero_grad()
        perte.backward()
        opt.step()
        pertes.append(float(perte.detach()))
    assert np.mean(pertes[-5:]) < np.mean(pertes[:5])
    r.eval()
    res = F.jouer_trou_formes(monde, r, trous[0], len(roles) - 1, "cpu", oracle=True)
    assert res["voie"] in ("forme", "construire") and "oracle : modèle" in res["verdicts"]
    res = F.jouer_trou_formes(monde, r, trous[1], len(roles) - 1, "cpu", oracle=False, scinde=True)
    assert res["voie"] in ("forme", "construire")


def test_variante_scindee(monde, trous, tmp_path):
    """Chaque pas 1 devient deux pas 1 sur le même calque : la décision « forme » seule, puis la construction de F4 pour TOUS les trous."""
    import numpy as np
    from pilote.code_trous import compacter
    from pilote.code_trous_reseau import Demonstrations
    v = monde.vocabulaire
    pas = [(t["numéro"], F.pas_du_trou_formes(monde, t)[0]) for t in trous[:16]]
    np.savez_compressed(tmp_path / "x-0.npz", **compacter(pas))
    r = F.scinder(tmp_path / "x-0.npz", tmp_path / "xs-0.npz", monde)
    assert r["pas après"] == r["pas avant"] + 16
    z = dict(np.load(tmp_path / "xs-0.npz"))
    tous = [Demonstrations.pas(z, i) for i in range(len(z["phases"]))]
    uns = [p for p in tous if p["phase"] == 1]
    assert len(uns) == 32
    for a, b in zip(uns[0::2], uns[1::2]):
        assert a["trou"] == b["trou"] and len(a["decisions"]) == 1 and int(a["decisions"][0][0][0]) == v.id("décision:forme")
        assert (a["lignes"] == b["lignes"]).all() and int(b["decisions"][0][0][0]) == v.id("décision:type")
        assert all(cs[:, 3].any() for _, cs in b["decisions"])
