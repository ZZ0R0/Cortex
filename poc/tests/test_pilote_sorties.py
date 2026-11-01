"""Vérifie la prose de 2Wiki sans la table des 28 relations (PLAN-REFLEXION §16 ; `pilote/sorties.py`, `etat.py`, `demonstrations.py`) :
les sorties d'un nœud sont celles que la base a (liens et couples verbe / rôle), suivre une sortie rend ses valeurs ; les démonstrations de
la politique (qui suit la table) se rejouent en sorties génériques, la phrase de la référence rendue depuis les pointeurs ; aucune relation
de la table n'est présentée ; un réseau au hasard sans table ne produit que des actions permises ; la valeur notée finit à une limite de
phrase ou de syntagme."""
from __future__ import annotations

import torch
from base_interaction import base_et_executeur
from test_interaction_trajectoires import QUESTIONS
from test_pilote_etat import tokeniseur

from intellect.conversation import Memoire
from intellect.requetes import Session
from pilote.demonstrations import convertir, convertir_tours, etendue_de_texte
from pilote.etat import S_ANSWER, S_FOLLOW, S_NOTE, Action, Etat
from pilote.sorties import CARTES, ExecuteurGenerique


def _executeur(plan2: bool = False):
    """L'exécuteur générique de la base minuscule (avec, au plan 2, la conversation et les chemins de calque)."""
    base, ex0 = base_et_executeur()
    return ExecuteurGenerique(base, ex0.graphies, titres=[], chemins=plan2, generiques=plan2)


def test_les_sorties_sont_celles_de_la_base_et_la_table_n_y_est_pas():
    """« Polish-Russian War » a la sortie `direct/patient/agent` (le patient d'un `direct`), dont la valeur est Xawery Żuławski ; aucun nom
    de la table (« director ») n'est une sortie ; une date n'a pas de sortie."""
    ex = _executeur()
    s = Session()
    film = ex.executer("resolve Polish-Russian War (Film)", s).valeurs[0].noeud
    sorties = ex.sorties(film)
    assert "direct/patient/agent" in sorties and "director" not in sorties
    assert not set(sorties) & set(CARTES)
    r = ex.executer(f"follow #{film} direct/patient/agent", s)
    assert r.valeurs and r.valeurs[0].texte == ex.executer(f"follow #{film} director", s).valeurs[0].texte
    for v in r.valeurs:
        assert ex.sorties(v.noeud) == ex.sorties(v.noeud)                # déterministe (l'ordre : compte, valeurs, nom)
    assert ex.executer(f"follow #{film} pas/une/sortie", s).texte == "none"


def test_une_question_se_convertit_en_sorties_generiques():
    """La trajectoire de la politique (`follow … director`, `follow … mother`) devient deux `follow` de sorties génériques, la phrase de la
    référence rendue depuis les pointeurs ; l'état n'a aucune relation de la table (ni élément de relation, ni sac)."""
    from intellect.interaction_trajectoires import construire
    from pilote.entrainer import collationner
    from pilote.modele import G_REL, Encodeur
    base, ex0 = base_et_executeur()
    t = construire(ex0, QUESTIONS[0])
    ex = _executeur()
    rec, c = convertir(ex, ex.sorties, tokeniseur(), t, relations=())
    assert rec is not None, c
    follows = [d for d in rec["decisions"] if d[0] == S_FOLLOW]
    assert follows and all(isinstance(d[3], str) for d in follows)                 # une sortie générique, jamais un indice de la table
    assert c["follow : une sortie générique"] == len(follows)
    assert c["phrase rendue depuis les pointeurs = phrase de référence"] == 1
    assert rec["decisions"][-1][0] == S_ANSWER
    lot = collationner([rec], Encodeur([]))
    assert not (lot["genre"] == G_REL).any() and lot["sac"].shape[-1] == 0


def test_une_conversation_se_convertit_et_recall_relit_la_sortie():
    """Les quatre tours de la conversation de `test_pilote_calques` rejoués sans la table : « recall director » de la politique pointe le
    fait du tour précédent, dont la relation est la sortie suivie (`direct/patient/agent`) ; la clé du fait présenté commence par la tête
    et le rôle du sujet (« direct patient : »)."""
    from test_pilote_calques import _tours
    _, tours = _tours()
    ex = _executeur(plan2=True)
    recs, c = convertir_tours(ex, ex.sorties, tokeniseur(), tours, Memoire(), relations=())
    assert len(recs) == 4, c
    assert c["phrase rendue depuis les pointeurs = phrase de référence"] == 4
    tok = tokeniseur()
    second = recs[2]
    fait = second["decisions"][0][1]
    assert tok.decode(second["faits"][fait][4]).startswith("direct patient :")


def test_un_reseau_au_hasard_sans_table_ne_produit_que_des_actions_permises():
    """Un pilote sans table (aucune relation présentée), au hasard, sur des questions de 2Wiki : chaque action est permise (vérifié par la
    boucle), aucune requête mal formée ; la phrase avec cache = la phrase sans cache."""
    from pilote.modele import construire_reseau
    from pilote.pilote import Pilote
    torch.manual_seed(0)
    tok = tokeniseur()
    r = construire_reseau(vocabulaire=tok.get_vocab_size(), d=32, couches=2, tetes=2, relations=0).eval()
    p = Pilote(r, tok, (), appareil="cpu")
    ex = _executeur()
    questions = [q["question"] for q in QUESTIONS]
    for c in p.repondre(questions, ex, lot=4):
        for (_, texte), res in zip(c.requetes, c.resultats):
            assert res.erreur not in ("malformed", "appel inconnu", "repère inconnu", "relation inconnue"), texte
    etats = [Etat(q, ex, tok, ex.sorties, ()) for q in questions[:3]]
    for e in etats:
        while e.fin is None:
            seqs = [p.sequence(e)]
            e.jouer(p._decider(p._passage(seqs), seqs, [e])[0])
    assert p._phrases(etats) == p._phrases_sans_cache(etats)


def test_la_valeur_notee_finit_a_une_limite_de_phrase():
    """« My favourite film is Talk It Or You'Ll Lose That Beat. » (la fin du titre de la conversation 1000351, que le petit tokeniseur des
    tests découpe en moins de 48 jetons) : la valeur ne peut finir que devant « . » (ou une virgule, un point-virgule…) ; « … Or You »
    (devant « ' ») n'est pas permise, le titre entier l'est."""
    ex = _executeur(plan2=True)
    tok = tokeniseur()
    s = Session(conversation=Memoire().ouvrir())
    s.nouveau_tour()
    q = "My favourite film is Talk It Or You'Ll Lose That Beat."
    e = Etat(q, ex, tok, ex.sorties, (), session=s)
    cle = etendue_de_texte(e, "My favourite film")
    entiere = etendue_de_texte(e, "Talk It Or You'Ll Lose That Beat")
    coupee = etendue_de_texte(e, "Talk It Or You")
    p = e.permis()
    assert entiere[1] in p.fins2 and coupee[1] not in p.fins2
    assert p.contient(Action(S_NOTE, etendue=cle, etendue2=entiere))
    assert not p.contient(Action(S_NOTE, etendue=cle, etendue2=coupee))
    assert e.fins_de_valeur()[-1] == len(e.jetons) - 1                  # le dernier jeton (le « . ») est une fin
    s.conversation.fermer()


def test_deux_sorties_aux_memes_mots_ont_deux_vecteurs():
    """`parent/enfant/pere` (le père du nœud) et `parent/pere/enfant` (ses enfants) ont les mêmes jetons : présentées en un seul nom (une
    moyenne), elles avaient le même vecteur. En deux noms, (« parent enfant », « pere ») et (« parent pere », « enfant ») diffèrent."""
    from pilote.etat import jetons_de_sortie
    from pilote.modele import deux_noms
    tok = tokeniseur()
    a, b = jetons_de_sortie(tok, "parent/enfant/pere"), jetons_de_sortie(tok, "parent/pere/enfant")
    assert [tok.decode(x).strip() for x in a] == ["parent enfant", "pere"] and [tok.decode(x).strip() for x in b] == ["parent pere", "enfant"]
    assert (a[0], a[1]) != (b[0], b[1])
    assert deux_noms([a[0], a[1]]) == (a[0], a[1]) and deux_noms(a[0]) == (a[0], ())


def test_l_alias_entrant_est_une_sortie():
    """§16.7 : « poland →alias→ polish » est un lien de « poland » ; « polish » le voit comme sortie `alias←`, dont la valeur est
    « poland » ; présenté en deux noms (« alias », « entrant ») et distinct de l'alias sortant. Une sortie de graphie n'est pas regroupée :
    « united states » a trois alias (« american », « america », « u.s. »), chacun une valeur."""
    from pilote.etat import jetons_d_arrivee, jetons_de_sortie
    from pilote.sorties import ALIAS_ENTRANT, GRAPHIES
    ex = _executeur()
    b, so = ex.base, ex.sorties
    poland, polish = b.id("poland"), b.id("polish")
    assert ALIAS_ENTRANT in so(polish) and ALIAS_ENTRANT in GRAPHIES
    assert [n for n, _ in so.suivre(polish, ALIAS_ENTRANT)] == [poland]
    assert "alias" in so(poland) and polish not in so.valeurs_brutes(poland).get(ALIAS_ENTRANT, {})
    s = Session()
    depart = next(v for v in ex.executer("resolve Polish", s).valeurs if v.noeud == polish)
    r = ex.executer(f"follow {depart.repere} {ALIAS_ENTRANT}", s)
    assert [v.noeud for v in r.valeurs] == [poland]
    assert len(so.suivre(b.id("united states"), "alias")) == 3
    tok = tokeniseur()
    a = jetons_de_sortie(tok, ALIAS_ENTRANT)
    assert [tok.decode(x).strip() for x in a] == ["alias", "entrant"] and a != jetons_de_sortie(tok, "alias")
    assert tok.decode(jetons_d_arrivee(tok, ALIAS_ENTRANT)).strip() == "alias entrant"


def test_la_politique_sur_les_comptes_generiques_suit_le_chemin_de_la_conversion():
    """§16.8 : la politique écrite, exécutée par `ExecuteurPolitique`, lit à chaque `follow` d'une relation de la table la sortie générique
    que la conversion choisira (`chemin_de_la_valeur`) — ses valeurs et ses comptes à elle ; la trajectoire se convertit sans perte, chaque
    `follow` en une sortie dont la liste de valeurs est celle de la trajectoire ; la phrase de la référence est rendue depuis les pointeurs."""
    from intellect.interaction_trajectoires import construire
    from pilote.sorties import ExecuteurPolitique, chemin_de_la_valeur
    base, ex0 = base_et_executeur()
    pol = ExecuteurPolitique(base, ex0.graphies, titres=[])
    ex = _executeur()
    for q in QUESTIONS:
        t = construire(pol, q)
        if not t.get("texte"):
            continue
        for requete, rendu in t["appels"]:
            if requete.startswith("follow ") and rendu != "none":
                assert "(" in rendu                                            # des valeurs avec leurs comptes
        rec, c = convertir(ex, ex.sorties, tokeniseur(), t, relations=())
        assert rec is not None, (q["question"], c)
        assert c["follow : égalité en tête différente de la table"] == 0
        assert c["follow : même liste de valeurs que la table"] == c["follow : une sortie générique"]
        assert c["phrase rendue depuis les pointeurs = phrase de référence"] == 1
    assert pol.comptes["follow : 1 sortie(s)"] > 0
    s = Session()
    film = ex.executer("resolve Polish-Russian War (Film)", s).valeurs[0].noeud
    tete = ex0.suivre(film, "director")[0][0]
    assert chemin_de_la_valeur(ex.sorties, film, "director", tete) == [(film, "direct/patient/agent")]
    assert chemin_de_la_valeur(ex.sorties, film, "director", None) == [(film, "direct/patient/agent")]
