"""Vérifie la conversion des trajectoires de référence en actions pointées (pilote/demonstrations.py) sur les cinq questions de
`test_interaction_trajectoires.py` posées à la base minuscule : chaque pas est dans le masque (sauf le follow vide, sauté), les actions
rejouées redonnent les mêmes résultats, et la phrase reconstruite depuis les pointeurs est exactement celle de la référence."""
from __future__ import annotations

from base_interaction import base_et_executeur
from test_interaction_trajectoires import QUESTIONS
from test_pilote_etat import tokeniseur

from intellect.interaction_trajectoires import construire
from pilote.demonstrations import convertir, segments_de_say
from pilote.etat import S_ANSWER, S_FOLLOW, S_REFUSE, S_RESOLVE, Action, Disponibles, Etat
from pilote.pilote import rendre_phrase


def _references():
    _, ex = base_et_executeur()
    return [construire(ex, q) for q in QUESTIONS]


def test_conversion_et_couverture():
    _, ex = base_et_executeur()
    tok, dispo = tokeniseur(), Disponibles(ex)
    total = 0
    for t in _references():
        rec, c = convertir(ex, dispo, tok, t)
        assert rec is not None, (t["question"], c)
        hors = sum(v for k, v in c.items() if k.startswith("hors masque"))
        assert hors == c["sautés (résultat vide ou erreur)"], c        # seul un pas vide ou en erreur sort du masque, et il est sauté
        assert c["résultat différent de la référence"] == 0
        total += c["dans le masque"]
        # rejouées, les actions pointées redonnent la phrase de la référence
        e = Etat(t["question"], ex, tok, dispo)
        for (s, a, b, rel, debut, fin, *_r) in rec["decisions"][:-1]:
            e.jouer(Action(s, a, b, rel, (debut, fin) if debut >= 0 else None))
        assert rendre_phrase(e, rec["say"], tok) == t["say"]
        assert rec["decisions"][-1][0] == (S_REFUSE if "know" in t["say"] else S_ANSWER)
    assert total >= 12
    rec, _ = convertir(ex, dispo, tok, _references()[0])
    assert [d[0] for d in rec["decisions"]] == [S_RESOLVE, S_FOLLOW, S_FOLLOW, S_ANSWER]


def test_refus_sans_le_follow_vide():
    """« Who is the spouse of the director of film Blind Shaft? » : la base n'a pas d'épouse pour Li Yang ; la référence écrit
    `follow #… spouse` → none ; le masque ne permet pas ce follow : la démonstration le saute et refuse directement."""
    _, ex = base_et_executeur()
    t = _references()[2]
    assert t["issue"] == "manque" and any(r == "none" for _, r in t["appels"])
    rec, c = convertir(ex, Disponibles(ex), tokeniseur(), t)
    assert c["sautés (résultat vide ou erreur)"] >= 1
    assert rec["decisions"][-1][0] == S_REFUSE


def test_phrase_en_pointeurs():
    """Les noms des nœuds présents deviennent des pointeurs (tous les slots qui portent ce texte)."""
    _, ex = base_et_executeur()
    tok = tokeniseur()
    rec, _ = convertir(ex, Disponibles(ex), tok, _references()[0])
    copies = [v for g, v in rec["say"] if g == 1]
    assert len(copies) >= 3                         # Polish-Russian War, Xawery Żuławski, Małgorzata Braunek
    e = Etat("x", ex, tok, Disponibles(ex))
    morceaux, recopies = segments_de_say("rien à recopier", e, tok)
    assert recopies == 0 and all(g == 0 for g, _ in morceaux)
