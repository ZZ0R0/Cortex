"""Vérifie le modèle d'interaction (intellect/interaction_modele.py, interaction_entrainer.py) : le tokeniseur (balises spéciales, chiffres
un par un, aller-retour exact), le masque de perte (ni la question ni les résultats de takalaya), le cache des clés et valeurs (même sortie
qu'un passage complet), et la boucle d'inférence de bout en bout : un réseau minuscule appris par cœur sur deux trajectoires écrit ses
requêtes, l'exécuteur y répond, la phrase sort."""
from __future__ import annotations

import pytest
import torch
from base_interaction import base_et_executeur

from intellect.interaction_entrainer import perte_masquee
from intellect.interaction_modele import Interacteur, apprendre_tokeniseur, construire_reseau, masque_de_perte
from intellect.interaction_trajectoires import construire
from test_interaction_trajectoires import QUESTIONS


@pytest.fixture(scope="module")
def trajectoires():
    _, ex = base_et_executeur()
    return [construire(ex, x) for x in QUESTIONS]


@pytest.fixture(scope="module")
def tok(trajectoires, tmp_path_factory):
    textes = [t["texte"] for t in trajectoires] * 20
    return apprendre_tokeniseur(textes, tmp_path_factory.mktemp("tok") / "tok.json", taille=600)


def test_tokeniseur_et_masque(trajectoires, tok):
    texte = trajectoires[0]["texte"]
    ids = tok.encode(texte).ids
    assert tok.decode(ids, skip_special_tokens=False) == texte
    for balise in ("<user>", "</user>", "<q>", "</q>", "<r>", "</r>", "<say>", "</say>"):
        assert tok.token_to_id(balise) in ids
    morceaux = tok.encode("#81234").tokens
    assert [m for m in morceaux if m.isdigit()] == list("81234")
    m = masque_de_perte(ids, tok)
    # rien de compté dans la question ni dans un résultat ; tout compté dans les requêtes et la phrase
    r, fr, user, fuser = (tok.token_to_id(x) for x in ("<r>", "</r>", "<user>", "</user>"))
    dedans_r = False
    for i, x in zip(ids, m):
        if i == r:
            dedans_r = True
        if dedans_r or i in (user, fuser):
            assert x == 0
        if i == fr:
            dedans_r = False
    assert m[ids.index(tok.token_to_id("<say>"))] == 1 and m[-1] == 1
    assert sum(m) > 0 and sum(m) < len(m)


def test_cache_egal_au_passage_complet(tok):
    torch.manual_seed(0)
    reseau = construire_reseau(tok.get_vocab_size(), d=64, couches=2, tetes=4, cachee=128, abandon=0.0).eval()
    ids = torch.randint(10, tok.get_vocab_size(), (2, 12))
    complet = reseau(ids)
    caches = [{} for _ in reseau.blocs]
    masque = torch.ones((2, 8), dtype=torch.bool)
    debut = reseau(ids[:, :8], torch.arange(8)[None].expand(2, 8), masque, caches)
    assert torch.allclose(debut, complet[:, :8], atol=1e-4)
    for k in range(8, 12):
        masque = torch.cat([masque, torch.ones((2, 1), dtype=torch.bool)], dim=1)
        pas = reseau(ids[:, k:k + 1], torch.full((2, 1), k), masque, caches)
        assert torch.allclose(pas[:, 0], complet[:, k], atol=1e-4)


def test_boucle_d_inference(trajectoires, tok):
    """Un réseau minuscule appris par cœur sur deux trajectoires : à l'inférence, il écrit les mêmes requêtes, l'exécuteur rend les mêmes
    résultats (insérés par la boucle, pas par le réseau), et la phrase est la bonne."""
    _, ex = base_et_executeur()
    appareil = "cuda" if torch.cuda.is_available() else "cpu"
    torch.manual_seed(0)
    reseau = construire_reseau(tok.get_vocab_size(), d=128, couches=2, tetes=4, cachee=256, abandon=0.0).to(appareil)
    choisis = [trajectoires[0], trajectoires[1]]
    encodes = [tok.encode(t["texte"]).ids for t in choisis]
    L = max(len(e) for e in encodes)
    ids = torch.zeros((2, L), dtype=torch.long)
    m = torch.zeros((2, L))
    for b, e in enumerate(encodes):
        ids[b, :len(e)] = torch.tensor(e)
        m[b, :len(e)] = torch.tensor(masque_de_perte(e, tok), dtype=torch.float32)
    ids, m = ids.to(appareil), m.to(appareil)
    opt = torch.optim.AdamW(reseau.parameters(), lr=3e-3)
    for _ in range(400):
        perte, _ = perte_masquee(reseau(ids[:, :-1]), ids[:, 1:], m[:, 1:])
        opt.zero_grad()
        perte.backward()
        opt.step()
    assert float(perte) < 0.05
    convs = Interacteur(reseau, tok, appareil).repondre([t["question"] for t in choisis], ex)
    for c, t in zip(convs, choisis):
        assert c.requetes == [tuple(x) for x in t["appels"]]
        assert c.say == t["say"]
        assert c.mal_formees == 0


def test_la_nouvelle_boucle_rend_les_memes_conversations(trajectoires, tok):
    """`Interacteur.repondre` (cache alloué une fois, places remplies au fil de l'eau, préremplissage incrémental, arrêts lus tous les
    `pas_par_lecture` pas, graphes CUDA sur la carte, un ou deux moteurs en alternance) rend les mêmes conversations que l'ancienne boucle `repondre_par_segments`,
    caractère pour caractère : sur un réseau au hasard (des générations longues, jusqu'à la borne de 200 jetons, des requêtes mal formées)
    et avec plus de questions que de places (une place resservie à une autre conversation). Sur le processeur, en float32 : un réseau au
    hasard a des logits presque plats, et en bf16 sur la carte deux jetons à quelques millièmes l'un de l'autre s'échangent d'un ordre de
    calcul à l'autre — l'ancienne boucle elle-même change de sortie quand on change la composition de ses lots (PLAN-AGENT §9.9) ; la
    carte est vérifiée sur les 12 576 questions du dev."""
    _, ex = base_et_executeur()
    appareil = "cpu"
    torch.manual_seed(1)
    reseau = construire_reseau(tok.get_vocab_size(), d=64, couches=2, tetes=4, cachee=128, abandon=0.0).to(appareil)
    questions = [t["question"] for t in trajectoires] * 3
    inter = Interacteur(reseau, tok, appareil)
    anciennes = inter.repondre_par_segments(questions, ex, lot=4)
    for places, pas, groupes in ((3, 8, 1), (5, 3, 1), (4, 8, 2), (5, 3, 2)):
        nouvelles = inter.repondre(questions, ex, lot=places, pas_par_lecture=pas, groupes=groupes)
        for a, n in zip(anciennes, nouvelles):
            assert (n.texte, n.say, n.requetes, n.mal_formees) == (a.texte, a.say, a.requetes, a.mal_formees)
