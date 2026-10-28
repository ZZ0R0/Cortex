"""Vérifie l'état du pilote et ses actions permises (pilote/etat.py) sur la base minuscule du modèle d'interaction : les relations
disponibles d'un nœud calculées en un passage sont celles où `Executeur.suivre` rend une valeur ; ce qui est permis à chaque pas ; une
action que takalaya ne permet pas n'est pas dans la liste ; deux chaînes qui finissent sur le même nœud peuvent être comparées."""
from __future__ import annotations

from functools import lru_cache

from base_interaction import DOCS, base_et_executeur

from pilote.demonstrations import etendue_de_texte
from pilote.etat import (N_DATE, N_ENTITE, S_ANSWER, S_COMPARE, S_FOLLOW, S_REFUSE, S_RESOLVE, S_SAME, Action, Disponibles, Etat,
                         descriptif_de_relation)
from intellect.requetes import RELATIONS


@lru_cache(maxsize=1)
def tokeniseur():
    """Un petit BPE appris sur les textes de la base minuscule et les questions des tests."""
    from pilote.jetons import apprendre
    from test_interaction_trajectoires import QUESTIONS
    textes = [t for _, t in DOCS] + [q["question"] for q in QUESTIONS] + [descriptif_de_relation(r) for r in RELATIONS] * 3
    return apprendre(textes * 5, taille=400)


def etat(question: str):
    _, ex = base_et_executeur()
    return Etat(question, ex, tokeniseur(), Disponibles(ex))


def test_disponibles_en_un_passage():
    """Pour chaque nœud nommé de la base minuscule : `calculer` (un passage) = `par_suivre` (28 appels de `suivre`)."""
    base, ex = base_et_executeur()
    d = Disponibles(ex)
    vus = 0
    for i in range(1, base.allocated()):
        if base.is_compound(i) or not base.name(i):
            continue
        assert d.calculer(i) == d.par_suivre(i), base.name(i)
        vus += 1
    assert vus > 20
    x = ex.resoudre("Xawery Żuławski")[0]
    noms = {RELATIONS[k] for k in d(x)}
    assert {"mother", "father", "date of birth", "place of birth"} <= noms
    assert "director" not in noms                 # Xawery Żuławski n'a pas de réalisateur : follow director n'est pas permis


def test_pas_a_pas():
    """resolve (un intervalle de la question) → un nœud ; follow permis seulement vers ses relations ; answer après une action."""
    e = etat("Who is the mother of the director of film Polish-Russian War (Film)?")
    p = e.permis()
    assert p.sortes[S_RESOLVE] and p.sortes[S_REFUSE] and not p.sortes[S_ANSWER] and not p.sortes[S_FOLLOW]
    e.jouer(Action(S_RESOLVE, etendue=etendue_de_texte(e, "Polish-Russian War (Film)")))
    assert e.requetes[0][0] == "resolve Polish-Russian War (Film)"
    film = e.noeuds[0]
    assert film.texte == "Polish-Russian War" and film.nature == N_ENTITE
    p = e.permis()
    assert p.sortes[S_ANSWER] and p.sortes[S_FOLLOW]
    director, mother = RELATIONS.index("director"), RELATIONS.index("mother")
    assert director in p.relations[0] and mother not in p.relations[0]
    assert not p.contient(Action(S_FOLLOW, a=0, relation=mother))       # une action que la base ne permet pas : hors de la liste
    e.jouer(Action(S_FOLLOW, a=0, relation=director))
    assert e.noeuds[1].texte == "Xawery Żuławski" and e.noeuds[1].parent == 0 and e.noeuds[1].relation == director
    assert director not in e.permis().relations.get(0, [])             # déjà suivie
    e.jouer(Action(S_FOLLOW, a=1, relation=mother))
    assert e.noeuds[2].texte == "Małgorzata Braunek"
    blocs = e.blocs()
    assert len(blocs) == 3 and blocs[2][1][0][8] == list(e.noeuds[2].nom)


def test_deux_noeuds():
    """compare : deux dates ; same : deux entités, y compris deux slots du même nœud (deux chaînes qui finissent au même endroit)."""
    e = etat("Which film came out first, Blind Shaft or The Mask Of Fu Manchu?")
    for texte in ("Blind Shaft", "The Mask Of Fu Manchu"):
        e.jouer(Action(S_RESOLVE, etendue=etendue_de_texte(e, texte)))
    pub = RELATIONS.index("publication date")
    e.jouer(Action(S_FOLLOW, a=0, relation=pub))
    e.jouer(Action(S_FOLLOW, a=1, relation=pub))
    dates = [x.slot for x in e.noeuds if x.nature == N_DATE]
    assert len(dates) == 2
    p = e.permis()
    assert p.seconds[(S_COMPARE, dates[0])] == [dates[1]]
    r = e.jouer(Action(S_COMPARE, a=dates[0], b=dates[1]))
    assert r.decision == ">"
    assert not e.permis().sortes[S_COMPARE]                              # déjà fait, dans les deux sens
    # deux slots du même nœud
    e2 = etat("Blind Shaft and Blind Shaft")
    i, j = etendue_de_texte(e2, "Blind Shaft")
    e2.jouer(Action(S_RESOLVE, etendue=(i, j)))
    n = len(e2.jetons)
    second = next((a, b) for a in range(j + 1, n) for b in range(a, n) if e2.texte_d_etendue(a, b) == "Blind Shaft")
    e2.jouer(Action(S_RESOLVE, etendue=second))
    assert e2.requetes[1][0] == "resolve Blind Shaft"
    assert e2.noeuds[0].repere == e2.noeuds[1].repere
    assert e2.permis().seconds[(S_SAME, 0)] == [1]
    assert e2.jouer(Action(S_SAME, a=0, b=1)).decision == "yes"
