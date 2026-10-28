"""Vérifie le réseau du pilote et sa boucle (pilote/modele.py, pilote/entrainer.py, pilote/pilote.py) sur la base minuscule : un lot
de démonstrations passe et la perte baisse en quelques pas ; un réseau au hasard ne produit que des actions permises (0 action mal
formée par construction) ; la phrase avec cache est la même que sans cache ; une décision ne voit pas l'avenir."""
from __future__ import annotations

import torch
from base_interaction import base_et_executeur
from test_interaction_trajectoires import QUESTIONS
from test_pilote_etat import tokeniseur

from intellect.interaction_trajectoires import construire
from intellect.requetes import RELATIONS
from pilote.demonstrations import convertir
from pilote.entrainer import collationner, descriptifs
from pilote.etat import Disponibles
from pilote.modele import Encodeur, construire_reseau
from pilote.pilote import Pilote


def _demonstrations():
    _, ex = base_et_executeur()
    tok, dispo = tokeniseur(), Disponibles(ex)
    return [convertir(ex, dispo, tok, construire(ex, q))[0] for q in QUESTIONS]


def _reseau():
    torch.manual_seed(0)
    return construire_reseau(vocabulaire=tokeniseur().get_vocab_size(), d=32, couches=2, tetes=2, relations=len(RELATIONS))


def test_perte_baisse():
    tok = tokeniseur()
    recs = _demonstrations()
    lot = collationner(recs, Encodeur(descriptifs(tok, RELATIONS)))
    r = _reseau()
    opt = torch.optim.AdamW(r.parameters(), lr=3e-3)
    pertes = []
    for _ in range(40):
        perte, details = r.perte(r(lot), lot)
        opt.zero_grad()
        perte.backward()
        opt.step()
        pertes.append(float(perte.detach()))
    assert pertes[-1] < 0.5 * pertes[0]
    assert set(details) >= {"sorte", "a", "b", "rel", "debut", "fin", "phrase"}


def test_pas_d_avenir():
    """Changer un nœud rendu au pas 2 ne change pas ce que voit la décision du pas 1 (l'attention par pas)."""
    tok = tokeniseur()
    rec = _demonstrations()[0]
    enc = Encodeur(descriptifs(tok, RELATIONS))
    lot = collationner([rec], enc)
    r = _reseau().eval()
    H = r(lot)
    lot2 = {k: v.clone() for k, v in lot.items()}
    s = enc.sequence(rec["q"], rec["blocs"], len(rec["decisions"]))
    dernier = s.idx_slot[-1]                     # le nœud rendu par le dernier follow
    lot2["nom"][0, dernier] = 5
    H2 = r(lot2)
    premiere = s.idx_act[1]
    assert torch.allclose(H[0, premiere], H2[0, premiere], atol=1e-6)
    assert not torch.allclose(H[0, s.idx_act[-1]], H2[0, s.idx_act[-1]], atol=1e-6)


def test_boucle_sans_action_mal_formee_et_cache():
    """Un réseau au hasard répond aux cinq questions : chaque action est dans le masque (vérifié par la boucle), chaque requête est
    exécutée sans erreur de forme ; la phrase avec cache = la phrase sans cache."""
    _, ex = base_et_executeur()
    tok = tokeniseur()
    p = Pilote(_reseau().eval(), tok, RELATIONS, appareil="cpu")
    convs = p.repondre([q["question"] for q in QUESTIONS], ex, lot=3)
    assert len(convs) == 5
    for c in convs:
        assert c.mal_formees == 0
        for (_, r), res in zip(c.requetes, c.resultats):
            assert res.erreur not in ("malformed", "appel inconnu", "repère inconnu", "relation inconnue"), r
    from pilote.etat import Etat
    etats = []
    for q in QUESTIONS[:3]:
        e = Etat(q["question"], ex, tok, Disponibles(ex))
        etats.append(e)
    actifs = list(range(3))
    while actifs:
        seqs = [p.enc.sequence(etats[i].jetons, etats[i].blocs(), etats[i].pas + 1) for i in actifs]
        actions = p._decider(p._passage(seqs), seqs, [etats[i] for i in actifs])
        for i, a in zip(actifs, actions):
            etats[i].jouer(a)
        actifs = [i for i in actifs if etats[i].fin is None]
    assert p._phrases(etats) == p._phrases_sans_cache(etats)


def test_trois_collations_identiques():
    """La collation numpy, la collation depuis les démonstrations compactées et la première version (témoin) rendent les mêmes tenseurs."""
    from pilote.entrainer import collationner_compacts, collationner_temoin, compacter
    tok = tokeniseur()
    recs = _demonstrations()
    enc = Encodeur(descriptifs(tok, RELATIONS))
    a = collationner(recs, enc)
    b = collationner_temoin(recs, enc)
    c = collationner_compacts([compacter(r, enc) for r in recs], len(RELATIONS), a["descriptifs"])
    for x in (b, c):
        assert set(x) == set(a)
        for k in a:
            assert torch.equal(a[k], x[k]), k
