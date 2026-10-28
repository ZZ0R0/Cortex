"""Vérifie le plan 2 porté dans le pilote (PLAN-REFLEXION §14 ; `pilote/etat.py`, `demonstrations.py`, `modele.py`, `entrainer.py`,
`pilote.py`) : une conversation rangée dans takalaya dont les faits sont des éléments pointables (`recall` = un fait pointé, `note` = deux
intervalles), une base à calques lue par les sorties de takalaya (`exits`, `general_role`) et des sortes d'action à portée pointée ; la
conversion des trajectoires de la politique sans trou du masque, et la phrase de la référence rendue depuis les pointeurs ; un réseau au
hasard qui ne produit que des actions permises ; la prose de 2Wiki hors conversation présentée exactement comme avant ; l'état d'un modèle
d'avant le plan 2 complété sans rien changer à ses sorties."""
from __future__ import annotations

import torch
from base_interaction import base_et_executeur
from test_conversation import _petite_base_de_code
from test_interaction_trajectoires import QUESTIONS
from test_pilote_etat import tokeniseur

from intellect.conversation import Memoire
from intellect.requetes import RELATIONS, Executeur, Lecteur, Session
from pilote.demonstrations import convertir, convertir_tours
from pilote.etat import (CALQUE_0, N_FAIT, N_TEXTE, N_TOUR, S_ANSWER, S_CALLERS, S_FACTS, S_NOTE, S_RECALL, S_RESOLVE, SANS, Action,
                         Disponibles, Etat, SortiesGeneriques)


def _executeur_plan2():
    """L'exécuteur de la base minuscule avec les requêtes de la conversation (`note`) et les chemins de calque (les trajectoires du plan 2)."""
    base, ex0 = base_et_executeur()
    return Executeur(base, ex0.graphies, titres=[], chemins=True, generiques=True)


def _tours():
    """Une conversation de quatre tours écrite par la politique du plan 2 (`interaction_trajectoires`) sur la base minuscule : « My sister
    is called Paule. », un dialogue (« Who directed Polish-Russian War (Film)? », « And who is the mother of the director? »), puis
    « What is my sister called? »."""
    from intellect.interaction_trajectoires import dialogue_dans_le_calque, tour_affirmation, tour_rappel_personnel
    ex = _executeur_plan2()
    conv = Memoire().ouvrir()
    s = Session(conversation=conv)
    s.nouveau_tour()
    tours = [tour_affirmation(ex, s, "my sister", "Paule", "My sister is called Paule.", "Your sister is called Paule")]
    tours += dialogue_dans_le_calque(ex, QUESTIONS[0], s)
    s.nouveau_tour()
    tours.append(tour_rappel_personnel(ex, s, "my sister", "What is my sister called?", "Your sister is called {V}", "Paule", 1))
    conv.fermer()
    for k, t in enumerate(tours, 1):
        t["tour"] = k
    return ex, tours


def test_une_conversation_se_convertit_sans_trou_et_le_fait_du_tour_1_est_pointe():
    """Chaque requête de la politique est dans le masque ; la phrase de chaque tour se rend exactement depuis les pointeurs ; au tour 4,
    `recall` pointe le fait du tour 1 (pas de mots écrits), et la phrase recopie sa valeur et son tour."""
    ex, tours = _tours()
    assert [t["sorte"] for t in tours] == ["affirmation", "dialogue1", "dialogue2", "final"]
    recs, c = convertir_tours(ex, Disponibles(ex), tokeniseur(), tours, Memoire())
    assert len(recs) == 4, c
    assert c["dans le masque"] == c["pas de la référence"] - c["sautés (résultat vide ou erreur)"]
    assert c["phrase rendue depuis les pointeurs = phrase de référence"] == 4
    assert recs[0]["decisions"][0][0] == S_NOTE
    assert recs[2]["decisions"][0][0] == S_RECALL                      # « And who is the mother of the director? » relit le tour 2
    final = recs[3]
    assert [d[0] for d in final["decisions"]] == [S_RECALL, S_ANSWER]
    fait = final["decisions"][0][1]
    assert final["faits"][fait][1] == 3                                 # écart de tour : le fait du tour 1, lu au tour 4
    assert tours[3]["say"] == "Your sister is called Paule (you told me at turn 1)."
    assert len([v for g, v in final["say"] if g == 1]) == 2             # « Paule » et « 1 » : deux pointeurs


def test_le_pilote_relit_le_calque_et_cite_le_tour():
    """Le pilote, joué à la main dans les actions que takalaya permet : le fait du tour 1 est un élément ; `recall` le rend avec son
    chemin de calque ; ses deux slots (la valeur, le tour) sont un texte et un tour ; la valeur notée au tour 1 est un slot de texte."""
    ex = _executeur_plan2()
    tok, dispo = tokeniseur(), Disponibles(ex)
    conv = Memoire().ouvrir()
    s = Session(conversation=conv)
    s.nouveau_tour()
    e = Etat("My sister is called Paule.", ex, tok, dispo, session=s)
    p = e.permis()
    assert p.sortes[S_NOTE] and not p.sortes[S_RECALL]
    from pilote.demonstrations import etendue_de_texte
    cle, valeur = etendue_de_texte(e, "My sister"), etendue_de_texte(e, "Paule")
    r = e.jouer(Action(S_NOTE, etendue=cle, etendue2=valeur))
    assert r.texte == "@1 [conversation › tour 1 · user] My sister = Paule"
    assert e.noeuds[0].nature == N_TEXTE and e.noeuds[0].texte == "Paule"
    assert not e.permis().sortes[S_NOTE]                               # une note par tour
    for _ in range(3):
        s.nouveau_tour()
    e = Etat("What is my sister called?", ex, tok, dispo, session=s)
    assert len(e.faits) == 1 and e.faits[0].ecart == 3
    assert e.permis().faits == [0]
    r = e.jouer(Action(S_RECALL, a=0))
    assert e.requetes[0] == ("recall @1", "@1 [conversation › tour 1 · user] My sister = Paule")
    assert [(x.nature, x.texte_recopie) for x in e.noeuds] == [(N_TEXTE, "Paule"), (N_TOUR, "1")]
    assert not e.permis().faits                                        # déjà relu
    conv.fermer()


def _question_de_code():
    """La question à deux calques de la petite base (`test_conversation._petite_base_de_code`) et la trajectoire de la politique, écrite
    comme `deux_calques.trajectoire` l'écrit (le dossier des tests s'y appelle `tests`, le calque des résultats `résultats`)."""
    m, f, test_f = _petite_base_de_code()
    lec = Lecteur(m, "p", racines_muettes={"p"})
    s = Session()
    appels = []
    gabarits = ("resolve pkg/a.py", "resolve f in {}", "callers {} in tests", "facts {} in résultats")
    for g in gabarits:
        q = g.format(appels[-1][2]) if appels else g
        r = lec.executer(q, s)
        appels.append((q, r.texte, r.valeurs[0].repere if r.valeurs else None))
    say = "The tests that call f: test_f (passed)."
    t = {"question": "Did the tests that call `f` (defined in `pkg/a.py`) pass?", "texte": "…", "appels": [(q, r) for q, r, _ in appels],
         "say": say, "type": "code:verdicts", "issue": "juste", "attendu": [["test_f", "passed"]]}
    return m, lec, t


def test_les_sorties_de_takalaya_sont_celles_du_lecteur():
    """`exits` + `general_role` (takalaya) = `Lecteur.sorties` (Python), nœud par nœud, sur la petite base de code."""
    m, lec, _ = _question_de_code()
    gen = SortiesGeneriques(lec)
    vus = 0
    for i in range(1, m.allocated()):
        assert gen.sorties(i) == lec.sorties(i), i
        vus += bool(gen.sorties(i))
    assert vus >= 3
    assert [chemin for _, chemin in gen.calques_presentes()] == ["résultats", "pkg", "tests"]


def test_une_question_a_deux_calques_se_convertit_et_se_rejoue():
    """Les quatre requêtes de la politique sont dans le masque, avec leurs portées pointées (SANS, le slot du fichier, le calque présenté
    `tests`, le calque présenté `résultats`) ; les résultats rejoués sont ceux de la référence ; la phrase se rend depuis les pointeurs, le
    verdict recopié du fait lu dans le calque des résultats (« passed »)."""
    _, lec, t = _question_de_code()
    tok, gen = tokeniseur(), SortiesGeneriques(lec)
    rec, c = convertir(lec, gen, tok, t)
    assert rec is not None, c
    assert c["dans le masque"] == 4 and c["résultat différent de la référence"] == 0, c
    assert c["phrase rendue depuis les pointeurs = phrase de référence"] == 1
    sortes = [d[0] for d in rec["decisions"]]
    assert sortes == [S_RESOLVE, S_RESOLVE, S_CALLERS, S_FACTS, S_ANSWER]
    portees = [d[10] for d in rec["decisions"][:-1]]
    assert portees == [SANS, 0, CALQUE_0 + 2, CALQUE_0 + 0]
    e = Etat(t["question"], lec, tok, gen)
    for (s, a, b, rel, debut, fin, _, _, _, _, portee, *_r) in rec["decisions"][:-1]:
        e.jouer(Action(s, a, b, rel, (debut, fin) if debut >= 0 else None, portee))
    assert e.noeuds[-1].nature == N_FAIT and e.noeuds[-1].texte_recopie == "passed"
    assert e.noeuds[0].chemin and e.noeuds[0].racine > 0             # le chemin de calque et la racine : la provenance du nœud
    assert not e.permis().contient(Action(S_FACTS, a=2, portee=CALQUE_0 + 0))      # déjà lu


def _reseau():
    from pilote.modele import construire_reseau
    torch.manual_seed(0)
    return construire_reseau(vocabulaire=tokeniseur().get_vocab_size(), d=32, couches=2, tetes=2, relations=len(RELATIONS))


def test_un_reseau_au_hasard_ne_produit_que_des_actions_permises():
    """Sur la question de code et sur une conversation, un réseau au hasard choisit seulement dans ce que takalaya permet (vérifié par
    la boucle) ; aucune requête mal formée ; la phrase avec cache = la phrase sans cache."""
    from pilote.pilote import Pilote
    tok = tokeniseur()
    p = Pilote(_reseau().eval(), tok, RELATIONS, appareil="cpu")
    _, lec, t = _question_de_code()
    for c in p.repondre([t["question"], "Which functions call `f` (defined in `pkg/a.py`)?"], lec, lot=2):
        for (_, r), res in zip(c.requetes, c.resultats):
            assert res.erreur not in ("malformed", "appel inconnu", "repère inconnu", "relation inconnue", "calque inconnu"), r
    ex = _executeur_plan2()
    mem = Memoire()
    sessions = [Session(conversation=mem.ouvrir()) for _ in range(2)]
    for k, question in enumerate(["My sister is called Paule.", "Who directed Polish-Russian War (Film)?", "What is my sister called?"]):
        for s in sessions:
            s.nouveau_tour()
        for c in p.repondre([question] * 2, ex, sessions=sessions, lot=2):
            for (_, r), res in zip(c.requetes, c.resultats):
                assert res.erreur not in ("malformed", "appel inconnu", "repère inconnu", "relation inconnue"), r
    etats = [Etat("What is my sister called?", ex, tok, Disponibles(ex), session=sessions[0]), Etat(t["question"], lec, tok, SortiesGeneriques(lec))]
    for e in etats:
        while e.fin is None:
            seqs = [p.sequence(e)]
            e.jouer(p._decider(p._passage(seqs), seqs, [e])[0])
    assert p._phrases(etats) == p._phrases_sans_cache(etats)


def test_l_apprentissage_et_les_trois_collations():
    """Un lot qui mêle une question de 2Wiki, quatre tours d'une conversation et une question à deux calques : la perte baisse, chaque
    sortie du plan 2 (portée, second intervalle) est apprise ; les trois collations rendent les mêmes tenseurs."""
    from intellect.interaction_trajectoires import construire
    from pilote.entrainer import collationner, collationner_compacts, collationner_temoin, compacter, descriptifs
    from pilote.modele import Encodeur
    tok = tokeniseur()
    base, ex0 = base_et_executeur()
    recs = [convertir(ex0, Disponibles(ex0), tok, construire(ex0, QUESTIONS[0]))[0]]
    ex, tours = _tours()
    recs += convertir_tours(ex, Disponibles(ex), tok, tours, Memoire())[0]
    _, lec, t = _question_de_code()
    recs.append(convertir(lec, SortiesGeneriques(lec), tok, t)[0])
    enc = Encodeur(descriptifs(tok, RELATIONS))
    a = collationner(recs, enc)
    b = collationner_temoin(recs, enc)
    c = collationner_compacts([compacter(r, enc) for r in recs], len(RELATIONS), a["descriptifs"])
    for x in (b, c):
        assert set(x) == set(a)
        for k in a:
            assert torch.equal(a[k], x[k]), k
    r = _reseau()
    opt = torch.optim.AdamW(r.parameters(), lr=3e-3)
    pertes = []
    for _ in range(40):
        perte, details = r.perte(r(a), a)
        opt.zero_grad()
        perte.backward()
        opt.step()
        pertes.append(float(perte.detach()))
    assert pertes[-1] < 0.5 * pertes[0]
    assert {"portee", "debut2", "fin2"} <= set(details)


def test_la_prose_hors_conversation_est_presentee_comme_avant_et_un_modele_d_avant_se_charge():
    """Sans conversation, sur la prose de 2Wiki : les blocs ont la forme d'avant (10 champs par nœud, 6 par action), la séquence n'a ni
    fait, ni calque, ni « sans portée », les traits du plan 2 et le second nom valent 0 ; un état sauvé avant le plan 2 (tables plus
    petites, sans les tables neuves) se charge, ses lignes gardées, les lignes neuves à zéro et les sortes neuves à −10⁴."""
    from intellect.interaction_trajectoires import construire
    from pilote.entrainer import collationner, descriptifs
    from pilote.modele import G_CALQUE, G_FAIT, G_SANS, T, Encodeur, adapter_etat
    tok = tokeniseur()
    _, ex = base_et_executeur()
    rec = convertir(ex, Disponibles(ex), tok, construire(ex, QUESTIONS[0]))[0]
    assert all(len(h) == 6 and all(len(n) == 10 for n in noeuds) for h, noeuds in rec["blocs"])
    assert all(len(d) == 10 for d in rec["decisions"]) and "faits" not in rec and "calques" not in rec
    lot = collationner([rec], Encodeur(descriptifs(tok, RELATIONS)))
    assert not ((lot["genre"] == G_FAIT) | (lot["genre"] == G_CALQUE) | (lot["genre"] == G_SANS)).any()
    for trait in ("tour", "racine", "drapeaux", "portee"):
        assert not lot["traits"][..., T[trait]].any()
    assert not lot["nom2"].any()
    r = _reseau()
    neuf = r.state_dict()
    ancien = {k: v.clone() for k, v in neuf.items() if not k.startswith(("vers_nom2", "proj.s2", "proj.qp", "proj.ap", "proj.kp"))
              and k not in ("traits.10.weight", "traits.11.weight", "traits.12.weight", "traits.13.weight")}
    for k, n in (("genre.weight", 10), ("traits.0.weight", 4), ("traits.1.weight", 8), ("sorte.weight", 7), ("sorte.bias", 7),
                 ("sorte_q.weight", 7)):
        ancien[k] = ancien[k][:n].clone()
    etat = adapter_etat(r, ancien)
    r.load_state_dict(etat, strict=True)
    assert torch.equal(r.sorte.weight[:7], ancien["sorte.weight"]) and not r.sorte.weight[7:].any()
    assert (r.sorte.bias[7:] == -1e4).all() and not r.traits[10].weight.any() and not r.vers_nom2.weight.any()


def test_seuls_les_intervalles_que_takalaya_resout_sont_permis_et_le_verdict_reste_a_sa_place():
    """Base à calques : `resolve` n'est permis que sur un intervalle que takalaya résout (« pkg/a.py », « pkg » sous SANS ; pas « pkg/a »,
    un chemin coupé) ; après le fichier, « f » se résout dans sa portée. La phrase ne recopie le verdict d'un fait qu'après le test pour
    lequel il a été lu ; un `facts` qui ne rend rien donne le slot « no result »."""
    from pilote.demonstrations import etendue_de_texte
    from pilote.pilote import copiables
    _, lec, t = _question_de_code()
    tok, gen = tokeniseur(), SortiesGeneriques(lec)
    e = Etat(t["question"], lec, tok, gen)
    p = e.permis()
    textes = {e.texte_d_etendue(*k): v for k, v in p.resolubles.items()}
    assert textes["pkg/a.py"] == [SANS] and SANS in textes["pkg"]          # « pkg » est aussi visible depuis les calques présentés
    assert "pkg/a" not in textes and "f" not in textes
    import re
    for texte in textes:                    # jamais un morceau de mot de la question
        assert re.search(r"(?<!\w)" + re.escape(texte) + r"(?!\w)", t["question"]), texte
    assert not p.contient(Action(S_RESOLVE, etendue=etendue_de_texte(e, "pkg/a"), portee=SANS))
    e.jouer(Action(S_RESOLVE, etendue=etendue_de_texte(e, "pkg/a.py"), portee=SANS))
    textes = {e.texte_d_etendue(*k): v for k, v in e.permis().resolubles.items()}
    assert textes["f"] == [0]                                           # « f » dans la portée du slot du fichier
    e.jouer(Action(S_RESOLVE, etendue=etendue_de_texte(e, "f"), portee=0))
    e.jouer(Action(S_CALLERS, a=1, portee=CALQUE_0 + 2))
    e.jouer(Action(S_FACTS, a=2, portee=CALQUE_0 + 0))                  # le test : un fait (« passed »)
    e.jouer(Action(S_FACTS, a=1, portee=CALQUE_0 + 0))                  # la fonction : aucun fait
    verdict, vide = e.noeuds[3], e.noeuds[4]
    assert (verdict.texte_recopie, verdict.parent) == ("passed", 2) and (vide.texte_recopie, vide.parent) == ("no result", 1)
    assert 3 not in copiables(e, [(1, 1), (0, 5)]) and 4 in copiables(e, [(1, 1), (0, 5)])
    assert 3 in copiables(e, [(1, 2), (0, 5)]) and 4 not in copiables(e, [(1, 2), (0, 5)])
    assert 3 not in copiables(e, [(1, 2), (0, 5), (0, 6), (0, 7)])     # trop loin du test
