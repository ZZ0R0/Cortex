"""Vérifie le réseau de l'interface générative (`intellect/interface_modele.py`) sur un tout petit modèle, sur le processeur : les
formes des sorties, le cache du décodeur (pas à pas = d'un coup), le faisceau, le tokeniseur appris sur quelques phrases."""
from __future__ import annotations

import torch

from intellect import interface_modele as M


def test_reseau_et_cache():
    torch.manual_seed(0)
    r = M.construire_reseau(vocabulaire=50, d=32, couches_encodeur=1, couches_decodeur=2, tetes=4, cachee=64, abandon=0.0).eval()
    src = torch.tensor([[5, 6, 7, 0], [8, 9, 0, 0]])
    tgt = torch.tensor([[M.DEBUT, 11, 12], [M.DEBUT, 13, 14]])
    logits = r(src, tgt)
    assert logits.shape == (2, 3, 50)
    memoire, masque = r.encoder(src)
    caches = [{"auto": {}, "croise": {}} for _ in r.decodeur]
    pas = [r.decoder(tgt[:, k:k + 1], memoire, masque, debut=k, caches=caches)[:, -1] for k in range(3)]
    assert torch.allclose(torch.stack(pas, 1), logits, atol=1e-4)


def test_faisceau():
    torch.manual_seed(0)
    r = M.construire_reseau(vocabulaire=40, d=32, couches_encodeur=1, couches_decodeur=1, tetes=4, cachee=64, abandon=0.0).eval()
    sortie = M.faisceau(r, torch.tensor([[5, 6, 7], [8, 9, 10]]), largeur=3, longueur_max=6)
    assert len(sortie) == 2 and all(1 <= len(h) <= 3 for h in sortie)
    assert all(h[k][0] >= h[k + 1][0] for h in sortie for k in range(len(h) - 1))      # classées du meilleur au moins bon


def test_tokeniseur(tmp_path):
    tok = M.apprendre_tokeniseur(["<m> nom <f> Ruth <r> instance of <o> impact crater", "Ruth is an impact crater on Venus."] * 20,
                                 tmp_path / "tok.json", taille=300)
    e = tok.encode("<f> Ruth <r> instance of")
    assert "<f>" in e.tokens and "<r>" in e.tokens
    assert M.nombre_de_parametres(M.construire_reseau(vocabulaire=300, d=32, couches_encodeur=1, couches_decodeur=1, tetes=4,
                                                     cachee=64)) > 0


def test_charger_tokeniseur_a_cote_du_modele(tmp_path):
    # le modèle garde le chemin absolu de son tokeniseur ; entraîné dans un autre dossier (supprimé depuis), il prend celui posé à côté
    M.apprendre_tokeniseur(["<f> Ruth <r> instance of <o> impact crater", "Ruth is an impact crater."] * 20,
                           tmp_path / "interface_generative.tokeniseur.json", taille=300)
    config = dict(vocabulaire=300, d=32, couches_encodeur=1, couches_decodeur=1, tetes=4, cachee=64)
    torch.save({"config": config, "etat": M.construire_reseau(**config).state_dict(),
                "tokeniseur": "/dossier/disparu/interface_generative.tokeniseur.json"}, tmp_path / "interface_generative.pt")
    modele = M.InterfaceGenerative.charger(tmp_path / "interface_generative.pt", appareil="cpu")
    assert "<f>" in modele.tokeniseur.encode("<f> Ruth").tokens
