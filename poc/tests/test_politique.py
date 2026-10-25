"""Vérifie la politique à pointeur : l'encodage d'une trace, une passe avant, une étape d'apprentissage qui fait baisser la perte."""
from __future__ import annotations

import math

import numpy as np
import torch

from intellect.plongements import Plongements
from intellect.politique import CANDIDATS_MAX, DIM, Encodeur, Politique, lots, perte_recompense


def trace_test():
    return {"question": "Who can kill the people?", "attendu": "earthquake",
            "lecture": {"verbe": {"id": 10, "nom": "kill"}, "parties": [{"role": "patient", "role_id": 20, "id": 11, "nom": "people"}],
                        "attendu": {"role": "agent", "role_id": 21}, "interrogatif": "who"},
            "candidats": [{"compose": 100, "rendu": "kill{agent: bombing, patient: people}", "compte": 20, "partie": {"id": 12, "nom": "bombing"}},
                          {"compose": 101, "rendu": "kill{agent: earthquake, patient: people}", "compte": 14, "partie": {"id": 13, "nom": "earthquake"}},
                          {"compose": 102, "rendu": "kill{agent: war}", "compte": 2, "partie": {"id": 14, "nom": "war"}}]}


def test_encodage_et_apprentissage():
    pl = Plongements(np.array([10, 11, 12, 13]), np.random.default_rng(0).standard_normal((4, DIM)).astype(np.float32))
    enc = Encodeur(pl)
    ex = enc.encoder(trace_test())
    assert ex is not None and ex.noms == ["bombing", "earthquake", "war"] and ex.cible == 1 and ex.regle == 0
    assert ex.candidats[2, 2 * DIM + 3] == 0.0 and ex.candidats[1, 2 * DIM + 3] == 1.0          # war n'a pas de vecteur
    assert ex.masque_lectures.sum() == 1 and (ex.lecture_de[:3] == 0).all()
    assert enc.encoder({"lecture": None, "candidats": []}) is None
    torch.manual_seed(0)
    modele = Politique(n_roles=16)
    exemples = [ex] * 8
    q, r, ml, c, ld, m, cible, _, justes = next(lots(exemples, 8, "cpu"))
    assert justes.shape == (8, CANDIDATS_MAX + 1) and list(justes[0, :3]) == [0.0, 1.0, 0.0] and justes[0, CANDIDATS_MAX] == 0.0
    scores = modele(q, r, ml, c, ld, m)
    assert scores.shape == (8, CANDIDATS_MAX + 1) and float(scores[0, 5]) < -1e8        # les cases vides sont masquées
    perte = torch.nn.CrossEntropyLoss()
    opt = torch.optim.Adam(modele.parameters(), lr=1e-3)
    avant = float(perte(modele(q, r, ml, c, ld, m), cible))
    for _ in range(15):
        opt.zero_grad(); l = perte(modele(q, r, ml, c, ld, m), cible); l.backward(); opt.step()
    modele.eval()
    assert float(perte(modele(q, r, ml, c, ld, m), cible)) < avant
    assert int(modele(q, r, ml, c, ld, m).argmax(dim=1)[0]) == 1


def test_deux_lectures():
    pl = Plongements(np.array([10, 11, 12, 13, 20]), np.random.default_rng(1).standard_normal((5, DIM)).astype(np.float32))
    tr = trace_test()
    seconde = {"verbe": {"id": 20, "nom": "copy"}, "parties": [], "attendu": {"role": "patient", "role_id": 22}, "interrogatif": "what",
               "candidats": [{"compose": 200, "rendu": "copy{agent: city, patient: system}", "compte": 3, "partie": {"id": 13, "nom": "earthquake"}}]}
    tr["lectures"] = [{**tr["lecture"], "candidats": tr["candidats"]}, seconde]
    ex = Encodeur(pl).encoder(tr)
    assert ex.masque_lectures.sum() == 2 and list(ex.lecture_de[:4]) == [0, 0, 0, 1] and ex.noms[3] == "earthquake"
    assert ex.cible == 1 and ex.regle == 0                                   # la première occurrence de la bonne réponse ; la règle : lecture 1
    assert list(ex.justes[:4]) == [0.0, 1.0, 0.0, 1.0] and ex.justes[CANDIDATS_MAX] == 0.0   # « earthquake » est juste dans les deux lectures


def test_justes_sans_bonne_reponse():
    """Quand aucun candidat n'est la réponse attendue, la seule case juste est « aucune »."""
    pl = Plongements(np.array([10]), np.zeros((1, DIM), np.float32))
    ex = Encodeur(pl).encoder({**trace_test(), "attendu": "volcano"})
    assert ex.cible == CANDIDATS_MAX and ex.justes.sum() == 1.0 and ex.justes[CANDIDATS_MAX] == 1.0


def test_perte_recompense():
    """La perte « récompense » (-log de la probabilité totale des cases justes) : nulle quand toute la masse est sur les cases justes,
    égale à -log(2/3) pour trois cases équiprobables dont deux justes, plus petite quand on déplace la masse vers les justes, et égale à
    l'entropie croisée quand une seule case est juste."""
    justes = torch.tensor([[1.0, 1.0, 0.0]])
    assert float(perte_recompense(torch.tensor([[30.0, 30.0, 0.0]]), justes)) < 1e-6                        # toute la masse sur les justes
    assert abs(float(perte_recompense(torch.tensor([[1.0, 1.0, 1.0]]), justes)) - (-math.log(2 / 3))) < 1e-5  # équiprobable : 2/3 juste
    uniforme = float(perte_recompense(torch.tensor([[0.0, 0.0, 0.0]]), justes))
    vers_les_justes = float(perte_recompense(torch.tensor([[1.0, 1.0, 0.0]]), justes))
    vers_la_fausse = float(perte_recompense(torch.tensor([[0.0, 0.0, 1.0]]), justes))
    assert vers_les_justes < uniforme < vers_la_fausse
    scores = torch.tensor([[0.3, -1.2, 2.0], [1.0, 0.0, 0.0]])
    une_juste = torch.tensor([[0.0, 0.0, 1.0], [0.0, 1.0, 0.0]])
    attendu = float(torch.nn.CrossEntropyLoss()(scores, torch.tensor([2, 1])))
    assert abs(float(perte_recompense(scores, une_juste)) - attendu) < 1e-5                                   # une seule case juste
