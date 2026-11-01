"""Les tests de l'encodeur par propagation du pilote sur le code (PLAN-FUSION F2, `pilote/code_graphe.py`).

Ce qu'on vérifie, sur le petit fichier des tests des commits (`test_pilote_commits.AVANT`, 14 fonctions, un import, une constante) :
(1) le calque de travail d'une tâche réelle : les éléments pointables sont ceux de l'état d'avant, dans le même ordre ; des voisins sont
    ajoutés (les parties du fichier, son calque) ; les arêtes attendues sont là — `corps#k` du fichier vers chaque fonction avec son rang,
    `dans` de la fonction vers le fichier, `cible` du but vers le fichier — chacune avec son inverse ; les lignes des nœuds ne portent aucun
    trait de contexte (les symboles 2 et 3, les catégories 4 à 11 et les drapeaux de contexte sont à zéro) ;
(2) la propagation est déterministe (deux passages, mêmes vecteurs) et la propagation incrémentale (`RapideGraphe`, cache `Vecteurs`) rend
    les vecteurs de la propagation complète à 1e-4 sur deux pas consécutifs ;
(3) le rembobinage des vecteurs d'activation : ce qui a été écrit à une étape jetée est oublié, le reste est gardé ;
(4) le masque est inchangé : avec l'état en calque de travail, toute suite de choix du constructeur finit sur une action que le masque de
    l'environnement accepte, et une partie à ouvrir par `lire` pointe sur sa ligne du calque (pas sur une ligne à part).
Les tests tournent sur l'environnement vivant de la réflexion et son module takalaya (`reflexion/module.py`) ; sautés s'il manque.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_pilote_commits as T  # noqa: E402 — le petit fichier, le module takalaya, les paquets

TRAITS = frozenset({"typee", "graphe"})


@pytest.fixture(scope="module")
def outils():
    from reflexion.environnement import Environnement
    from pilote import code_commits
    from pilote.code_commits_demonstrations import TOKENISEUR, valeurs_du_train, vocabulaire_etendu
    from pilote.code_etat import Jetons
    from pilote.code_graphe import amorcer_graphe, roles_d_arete_du_vocabulaire
    from pilote.code_texte import alphabet
    from pilote.jetons import charger
    if not TOKENISEUR.exists():
        pytest.skip("le tokeniseur du pilote sur le code manque")
    tk = T.module()
    code_commits.installer_controle_neutre()
    tok = charger(TOKENISEUR)
    monde, preparee = code_commits.monde_de_la_tache(tk, T.tache())
    ops = [o for _, suite in preparee["morceaux"] for o in suite]
    env = Environnement(monde, preparee)
    alpha = alphabet(tok, ["strict", "total_vus", "False", "'x'"], k=16)
    v = vocabulaire_etendu(None, valeurs_du_train([(T.paquet(), ops)] * 25), alpha, env=env)
    v.gele = False
    amorcer_graphe(v, env)
    v.gele = True
    env.fermer()
    return {"tk": tk, "tok": tok, "jetons": Jetons(tok), "alphabet": alpha, "vocabulaire": v,
            "roles": roles_d_arete_du_vocabulaire(v.symboles)}


def environnement(outils):
    from reflexion.environnement import Environnement
    from pilote import code_commits
    monde, preparee = code_commits.monde_de_la_tache(outils["tk"], T.tache())
    return Environnement(monde, preparee)


def reseau(outils, d: int = 32, tours: int = 3):
    import torch
    from pilote.code_graphe import PiloteGraphe
    torch.manual_seed(0)
    r = PiloteGraphe(len(outils["vocabulaire"].symboles), outils["tok"].get_vocab_size(), outils["roles"], d=d, tours=tours,
                     couches_decodeur=1, tetes=4)
    r.eval()
    return r


def test_le_calque_de_travail_d_une_tache_reelle(outils):
    from pilote.code_etat import C_CATEGORIES, C_DRAPEAUX, D_CACHE, D_CALQUE, D_NEUF, D_REMPLACE, G_BUT, G_CACHE, G_NOEUD, Etat
    from pilote.code_graphe import EtatGraphe
    env = environnement(outils)
    try:
        obs = env.observer()
        v, j = outils["vocabulaire"], outils["jetons"]
        plat = Etat(env, obs, v, j, frozenset({"typee"}))
        etat = EtatGraphe(env, obs, v, j, TRAITS)
        # (1a) les mêmes éléments pointables, dans le même ordre
        assert len(etat.elements) == len(plat.elements)
        assert [e.noeud for e in etat.elements] == [e.noeud for e in plat.elements]
        assert etat.visibles == plat.visibles
        assert etat.voisins, "aucun voisin ajouté"
        lignes = np.array(etat.lignes())
        assert lignes.shape[0] == len(etat.elements) + len(etat.voisins) == len(etat.cles)
        # (1b) les arêtes attendues : le fichier (la cible) contient ses fonctions par `corps#k` ; chaque fonction est `dans` le fichier ;
        #      le but vise le fichier ; chaque arête a son inverse
        fichier = env.pile[0].cible
        assert env.type_de(fichier) == "fichier"
        k_fichier = etat.index_du_noeud[fichier]
        aretes = etat.aretes()
        roles = {r for _, _, r, _ in aretes}
        assert "arête:corps" in roles and "arête:corps⁻¹" in roles and "arête:dans" in roles and "arête:cible" in roles, roles
        corps = sorted((g, t) for s, t, r, g in aretes if s == k_fichier and r == "arête:corps")
        assert len(corps) >= 30 and corps[0][0] == 1 and [g for g, _ in corps] == list(range(1, len(corps) + 1)), corps[:5]
        noms = [env.nom_de(etat.noeud_de_la_ligne(t)) for _, t in corps]          # les instructions du fichier : import, lignes vides, fonctions
        assert "compter" in noms and "saluer" in noms, noms
        k_compter = corps[noms.index("compter")][1]
        assert env.type_de(etat.noeud_de_la_ligne(k_compter)) == "fonction"
        assert (k_compter, k_fichier, "arête:dans", 0) in aretes
        assert (k_fichier, k_compter, "arête:dans⁻¹", 0) in aretes
        buts = [k for k, e in enumerate(etat.elements) if e.ligne[0] == G_BUT]
        assert (buts[0], k_fichier, "arête:cible", 1) in aretes
        for s, t, r, g in aretes:
            assert 0 <= s < lignes.shape[0] and 0 <= t < lignes.shape[0] and s != t
        # (1c) les lignes des nœuds sont structurelles : rien du contexte du pas
        noeuds = np.isin(lignes[:, 0], (G_NOEUD, G_CACHE))
        assert noeuds.sum() >= 15
        assert not lignes[noeuds][:, 3:5].any(), "symboles de contexte (sorte du but, verdict) présents"
        cat = lignes[noeuds][:, C_CATEGORIES]
        assert not cat[:, 4:].any(), "catégories de contexte présentes"
        assert cat[:, 1].max() >= 1, "la profondeur de calque n'est pas lue"
        assert not (lignes[noeuds][:, C_DRAPEAUX] & ~(D_NEUF | D_CALQUE | D_REMPLACE | D_CACHE)).any(), "drapeaux de contexte présents"
        # le tableau des arêtes pour le réseau : rôles compacts, rangs bornés
        r = reseau(outils)
        a = etat.aretes_tableau(r.role_id)
        assert a.shape == (len(aretes), 4) and a[:, 2].min() >= 1 and a[:, 3].max() < 64
    finally:
        env.fermer()


def test_la_propagation_est_deterministe_et_l_incrementale_egale_la_complete(outils):
    import torch
    from pilote.code_graphe import EtatGraphe, RapideGraphe
    env = environnement(outils)
    try:
        v, j = outils["vocabulaire"], outils["jetons"]
        r = reseau(outils)
        rapide = RapideGraphe(r, incremental=True)
        ecarts, tailles = [], []
        for k, action in enumerate([None, None, f"lire #{env.pile[0].cible} corps#14"]):      # deux fois le même état, puis un autre
            if action:
                assert env.agir(action).startswith("ok")
            obs = env.observer()
            etat = EtatGraphe(env, obs, v, j, TRAITS)
            lignes = np.array(etat.lignes(), dtype=np.int32)
            a = torch.as_tensor(etat.aretes_tableau(r.role_id)).long()
            vide = torch.zeros((0, lignes.shape[1]), dtype=torch.long)
            with torch.inference_mode():
                H1, _ = r.preparer(torch.as_tensor(lignes).long(), vide, a)
                H2, _ = r.preparer(torch.as_tensor(lignes).long(), vide, a)
            assert torch.equal(H1, H2), "deux passages, des vecteurs différents"
            pas = rapide.pas(lignes, etat, env.etape)
            ecarts.append(float((pas.H - H1[0]).abs().max()))
            tailles.append(lignes.shape[0])
            assert pas.H.shape == (1 + lignes.shape[0], r.d)
        assert max(ecarts) < 1e-4, ecarts
        c = rapide.compteurs
        # le même état deux fois : au second pas, seul le résumé est recalculé ; au troisième (la fenêtre a changé), tout l'est
        assert c["pas"] == 3 and c["recalculés"] == (tailles[0] + 1) + 1 + (tailles[2] + 1), (c, tailles)
    finally:
        env.fermer()


def test_l_inference_numpy_rend_les_vecteurs_du_modele(outils):
    """`RapideGrapheNumpy` (propagation et décodeur en numpy) rend l'état encodé de `PiloteGraphe` à 1e-4, et les mêmes scores de candidats
    que `RapideGraphe` (torch) sur une décision."""
    import torch
    from pilote.code_etat import K
    from pilote.code_graphe import EtatGraphe, RapideGraphe, RapideGrapheNumpy
    env = environnement(outils)
    try:
        v, j = outils["vocabulaire"], outils["jetons"]
        r = reseau(outils)
        obs = env.observer()
        etat = EtatGraphe(env, obs, v, j, TRAITS)
        lignes = np.array(etat.lignes(), dtype=np.int32)
        a = torch.as_tensor(etat.aretes_tableau(r.role_id)).long()
        with torch.inference_mode():
            H, _ = r.preparer(torch.as_tensor(lignes).long(), torch.zeros((0, lignes.shape[1]), dtype=torch.long), a)
        pn = RapideGrapheNumpy(r).pas(lignes, etat, 0)
        assert float(np.abs(pn.H - H[0].numpy()).max()) < 1e-4
        pt = RapideGraphe(r, incremental=False).pas(lignes, etat, 0)
        cands = np.array([[k, 0, 0, -1] for k in range(min(8, len(etat.elements)))], dtype=np.int64)
        pn.ajouter(K["sorte"], 0, None)
        pt.ajouter(K["sorte"], 0, None)
        sn, _ = pn.scorer(cands)
        st, _ = pt.scorer(cands)
        assert float(np.abs(np.asarray(sn) - st.numpy()).max()) < 1e-3, (sn, st)
    finally:
        env.fermer()


def test_le_rembobinage_des_vecteurs():
    from pilote.code_graphe import Vecteurs
    vs = Vecteurs()
    vs.avancer()                                                              # pas 1, étape 1
    vs.marquer(1)
    vs.set(("n", 10), b"a", (), np.zeros((4, 8), dtype=np.float32))
    vs.set(("n", 11), b"b", (), np.ones((4, 8), dtype=np.float32))
    vs.avancer()                                                              # pas 2, étape 2
    vs.marquer(2)
    assert vs.get(("n", 10)) is not None and vs.get(("n", 11)) is not None    # vus au pas précédent : valables
    vs.set(("n", 12), b"c", (), np.ones((4, 8), dtype=np.float32))
    vs.set(("n", 10), b"a'", (), np.ones((4, 8), dtype=np.float32))          # réécrit à l'étape 2
    vs.toucher(("n", 11))                                                     # propre à ce pas : revu
    assert len(vs) == 3
    assert vs.rembobiner(1) == 2 and len(vs) == 1 and ("n", 11) in vs.table and ("n", 12) not in vs.table
    assert ("n", 10) not in vs.table, "un nœud réécrit à l'étape jetée est oublié (sa valeur d'avant n'est pas gardée : elle est recalculée)"
    assert vs.etape == 1
    vs.avancer()                                                              # pas 3 : l'entrée de 11, vue au pas 2, vaut encore
    assert vs.get(("n", 11)) is not None
    vs.avancer()                                                              # pas 4 : plus vue depuis deux pas, elle ne vaut plus
    assert vs.get(("n", 11)) is None


def test_le_masque_est_inchange_et_une_partie_pointe_sur_sa_ligne(outils):
    from reflexion.solveurs import dans_le_masque
    from pilote.code_demonstrations import constructeur_de
    from pilote.code_graphe import EtatGraphe
    env = environnement(outils)
    try:
        v, j = outils["vocabulaire"], outils["jetons"]
        essais, parties_pointees, parties_a_part = [], 0, 0
        for action in [None, f"lire #{env.pile[0].cible} corps#14", "ouvrir_sous_tâche modifier_portée #%d partie=compter" % env.pile[0].cible]:
            if action:
                assert env.agir(action).startswith("ok"), action
            obs = env.observer()
            etat = EtatGraphe(env, obs, v, j, TRAITS)
            c = constructeur_de(env, etat, TRAITS, outils["alphabet"], outils["tok"])
            for sorte in c.sortes_permises():
                for premier in (True, False):
                    c.commencer(sorte)
                    n = 0
                    while (d := c.decision()) is not None and n < 60:
                        assert d.candidats, (sorte, d.sorte)
                        if sorte == "lire" and d.sorte == "partie_lue":
                            parties_pointees += sum(x.element >= 0 for x in d.candidats if x.cle[0] == "partie")
                            parties_a_part += sum(x.element < 0 for x in d.candidats if x.cle[0] == "partie")
                        c.choisir(0 if premier else len(d.candidats) - 1)
                        n += 1
                    essais.append((c.texte(), dans_le_masque(env, c.texte(), obs["permis"], obs["éléments"])))
        hors = [(t, r) for t, (ok, r) in essais if not ok]
        assert len(essais) > 20 and not hors, hors[:5]
        assert parties_pointees > 0 and parties_a_part == 0, (parties_pointees, parties_a_part)
    finally:
        env.fermer()
