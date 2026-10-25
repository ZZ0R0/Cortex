"""Vérifie la politique à pointeur : l'encodage d'une trace, une passe avant, une étape d'apprentissage qui fait baisser la perte."""
from __future__ import annotations

import numpy as np
import torch

from intellect.plongements import Plongements
from intellect.politique import CANDIDATS_MAX, DIM, Encodeur, Politique, lots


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
    assert enc.encoder({"lecture": None, "candidats": []}) is None
    torch.manual_seed(0)
    modele = Politique(n_roles=16)
    exemples = [ex] * 8
    q, r, c, m, cible, _ = next(lots(exemples, 8, "cpu"))
    scores = modele(q, r, c, m)
    assert scores.shape == (8, CANDIDATS_MAX + 1) and float(scores[0, 5]) < -1e8        # les cases vides sont masquées
    perte = torch.nn.CrossEntropyLoss()
    opt = torch.optim.Adam(modele.parameters(), lr=1e-3)
    avant = float(perte(modele(q, r, c, m), cible))
    for _ in range(15):
        opt.zero_grad(); l = perte(modele(q, r, c, m), cible); l.backward(); opt.step()
    modele.eval()
    assert float(perte(modele(q, r, c, m), cible)) < avant
    assert int(modele(q, r, c, m).argmax(dim=1)[0]) == 1
