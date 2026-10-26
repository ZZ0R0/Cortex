"""Vérifie le marcheur appris (intellect/marcheur.py) sur une base minuscule : les sorties d'un nœud, le départ, la recherche en largeur
(la démonstration), l'encodage, une passe d'apprentissage qui fait baisser la perte puis une marche qui arrive à la réponse, et le pas
de décision des comparaisons."""
from __future__ import annotations

import numpy as np
import takalaya
import torch

from cortex.analyse import analyser
from ingestion.vers_takalaya import FAMILLES, Ingestion
from intellect.marcheur import (CASE_REPONDRE, DIM, FINALES, K, SAUTS, But, Relation, nom_de_relation, partage, Depart, Encodeur, Etat, Graphe, Marcheur, ReseauMarcheur, au_test,
                                exemples_de_demonstration, finale_attendue, lots, nom_de_sortie, perte_cases_justes,
                                plus_courts_chemins, sous_buts)
from intellect.plongements import Plongements

DOCS = [("Polish-Russian War", "Polish-Russian War is a 2009 Polish film directed by Xawery Żuławski."),
        ("Xawery Żuławski", "Xawery Żuławski (born 22 December 1971 in Warsaw) is a Polish film director. "
                            "He is the son of Andrzej Żuławski and Małgorzata Braunek."),
        ("Blind Shaft", "Blind Shaft is a 2003 Chinese film directed by Li Yang.")]


def base_minuscule():
    """Trois articles ingérés comme le corpus : un film, son réalisateur (naissance, lieu, parents), un second film."""
    t = takalaya.Takalaya("en", **FAMILLES)
    ing = Ingestion(t)
    for (titre, _), mots in zip(DOCS, analyser([texte for _, texte in DOCS])):
        ing.document(mots, titre)
    return t


def plongements_aleatoires(base) -> Plongements:
    """Un vecteur par notion (tiré au sort, fixé) : le test ne porte pas sur la qualité des plongements."""
    ids = [i for i in range(1, base.allocated()) if not base.is_compound(i) and base.name(i)]
    return Plongements(np.array(ids), np.random.default_rng(0).standard_normal((len(ids), DIM)).astype(np.float32))


def test_sorties_et_texte():
    """Depuis le film : le lien `→publication→ date`, les liens `→pays→`, et l'autre partie de l'événement `direct` (le réalisateur, par
    `patient→agent`) ; depuis le réalisateur : ses parents par `enfant→parent`. Le texte d'une date est « AAAA-MM-JJ »."""
    t = base_minuscule()
    g = Graphe(t)
    film = t.id("polish russian war")
    sorties = g.sorties(film)
    noms = {nom_de_sortie(g, s): g.texte(s.cible) for s in sorties}
    assert noms["patient→agent(direct)"] == "xawery żuławski"
    assert noms["→publication→"] == "2009-00-00"
    assert "poland" in {g.texte(s.cible) for s in sorties if nom_de_sortie(g, s) == "→pays→"}
    # le verbe « direct » est une cible de lien (`→patient→ direct`), mais depuis ce verbe aucun événement n'est une sortie : il n'y est
    # que la tête, pas une partie
    verbe = t.id("direct")
    assert all(s.genre == "lien" for s in g.sorties(verbe))
    realisateur = t.id("xawery żuławski")
    parents = {g.texte(s.cible) for s in g.sorties(realisateur) if nom_de_sortie(g, s) == "enfant→parent(parent)"}
    assert parents == {"andrzej żuławski", "małgorzata braunek"}
    date = next(s.cible for s in g.sorties(realisateur) if nom_de_sortie(g, s) == "→naissance→")
    assert g.est_date(date) and g.valeur(date) == 19711222.0 and g.texte(date) == "1971-12-22"
    assert g.doc_principal(film) is not None
    # un événement mis à 0 par `set_compound_count` n'est plus une sortie ; remis à 1, il revient
    ev = next(s.evenement for s in sorties if s.genre == "evenement")
    t.set_compound_count(ev, 0)
    g.oublier(film)
    assert all(s.genre == "lien" for s in g.sorties(film))
    t.set_compound_count(ev, 1)
    g.oublier(film)
    assert any(s.evenement == ev for s in g.sorties(film))
    # la coupure à K : un graphe à k = 1 ne garde que la sortie la plus comptée
    assert len(Graphe(t, k=1).sorties(realisateur)) == 1 and len(g.toutes_les_sorties(realisateur)) > 1


def test_depart_par_les_titres_et_la_casse():
    titres = ["Blind Shaft", "The Mask of Fu Manchu", "Charles Brabin", "Li Yang"]
    assert Depart.titres_dans("Which film came out first, Blind Shaft or The Mask Of Fu Manchu?", titres) == ["Blind Shaft", "The Mask of Fu Manchu"]
    assert Depart.titres_dans("Who is the mother of the director of film Polish-Russian War (Film)?", ["Polish-Russian War (film)", "Xawery Żuławski"]) == ["Polish-Russian War (film)"]
    assert Depart.casse_de_titre("Who is the mother of the director of film Polish-Russian War (Film)?") == ["Polish-Russian War (Film)"]
    assert Depart.casse_de_titre("Which film came out first, Blind Shaft or The Mask Of Fu Manchu?") == ["Blind Shaft", "The Mask Of Fu Manchu"]
    t = base_minuscule()
    d = Depart(t)
    assert d.entites("Who directed Blind Shaft?", [("Blind Shaft", []), ("Li Yang", [])]) == [("Blind Shaft", t.id("blind shaft"))]
    assert d.entites("Who directed Polish-Russian War (Film)?") == [("Polish-Russian War (Film)", t.id("polish russian war"))]


def test_recherche_en_largeur():
    """La démonstration vient de la base : du film à la mère du réalisateur en deux pas, `patient→agent(direct)` puis
    `enfant→parent(parent)` ; du réalisateur à sa date de naissance en un pas ; rien vers une réponse absente ; la coupure à K peut
    cacher un chemin que toutes les sorties trouvent."""
    t = base_minuscule()
    g = Graphe(t)
    film, realisateur = t.id("polish russian war"), t.id("xawery żuławski")
    d = plus_courts_chemins(g, film, But(g, "Małgorzata Braunek"))
    assert d is not None and d.longueur == 2 and d.buts == {t.id("małgorzata braunek")}
    assert d.roles(g) == "patient→agent(direct) · enfant→parent(parent)"
    assert set(d.bons) == {film, realisateur} and len(d.chemins) == 1
    # le but par la valeur d'une date, avec la tolérance sur le jour inconnu
    d = plus_courts_chemins(g, realisateur, But(g, "22 December 1971"))
    assert d is not None and d.longueur == 1 and d.roles(g) == "→naissance→"
    assert plus_courts_chemins(g, film, But(g, "1971")) .longueur == 2            # film → réalisateur → sa naissance (année seule)
    assert plus_courts_chemins(g, film, But(g, "Li Yang")) is None               # pas de chemin : l'autre film n'est pas relié
    assert plus_courts_chemins(g, film, But(g, "polish russian war")).longueur == 0   # la réponse est le départ
    # hors des K : à k = 1, seule la sortie la plus comptée du réalisateur (→lieu_naissance→ warsaw, compte 2) reste
    g1 = Graphe(t, k=1)
    assert plus_courts_chemins(g1, realisateur, But(g1, "Małgorzata Braunek")) is None
    assert plus_courts_chemins(g1, realisateur, But(g1, "Małgorzata Braunek"), toutes=True) is not None
    assert plus_courts_chemins(g1, realisateur, But(g1, "Warsaw")).longueur == 1


def test_apprentissage_et_marche():
    """Les pas de la démonstration encodés ; quelques pas d'AdamW font baisser la perte ; le marcheur, en mode glouton, part du film et
    s'arrête sur la mère du réalisateur."""
    t = base_minuscule()
    g = Graphe(t)
    enc = Encodeur(g, plongements_aleatoires(t))
    film = t.id("polish russian war")
    question = "Who is the mother of the director of film Polish-Russian War?"
    demo = plus_courts_chemins(g, film, But(g, "Małgorzata Braunek"))
    exemples = exemples_de_demonstration(enc, question, demo, k=0, n_entites=1)
    assert len(exemples) == 3                                   # au film, au réalisateur, à la mère (« répondre ici »)
    assert exemples[0].justes.sum() == 1 and exemples[0].justes[CASE_REPONDRE] == 0 and exemples[2].justes[CASE_REPONDRE] == 1
    assert exemples[1].hist_roles[0] != 0 and exemples[1].masque.sum() == len(g.sorties(t.id("xawery żuławski"))) + 1
    # la seconde question : « when was the director born » → la date, pour que le réseau doive lire la question
    question2 = "When was the director of film Polish-Russian War born?"
    demo2 = plus_courts_chemins(g, film, But(g, "22 December 1971"))
    exemples += exemples_de_demonstration(enc, question2, demo2, k=0, n_entites=1)
    torch.manual_seed(0)
    reseau = ReseauMarcheur(enc.n_roles, d=64, couches=1)
    lot = next(lots(exemples, len(exemples), "cpu"))
    reseau.eval()
    avant = float(perte_cases_justes(reseau(*lot[:8]), lot[8]))
    opt = torch.optim.AdamW(reseau.parameters(), lr=3e-3)
    reseau.train()
    for _ in range(60):
        opt.zero_grad()
        perte = perte_cases_justes(reseau(*lot[:8]), lot[8])
        perte.backward()
        opt.step()
    reseau.eval()
    apres = float(perte_cases_justes(reseau(*lot[:8]), lot[8]))
    assert apres < avant and apres < 0.2
    m = Marcheur(g, enc, reseau)
    with torch.no_grad():
        r1, r2 = m.repondre_lot([(question, None, [("Polish-Russian War", film)]), (question2, None, [("Polish-Russian War", film)])])
    assert r1.texte == "małgorzata braunek" and [nom_de_sortie(g, s) for s in r1.marches[0].sorties] == ["patient→agent(direct)", "enfant→parent(parent)"]
    assert r2.texte == "1971-12-22"
    assert "małgorzata braunek" in m.lire(r1)
    sans = m.repondre_lot([("Who?", None, [("Inconnu", None)])])[0]
    assert sans.texte is None and sans.raison == "entité absente"


def test_decision_et_preuves():
    """Le pas de décision : deux marches arrêtées sur deux dates → les quatre actions finales, le signe de la différence ; les sous-buts
    lus dans les preuves ; l'action finale attendue."""
    t = base_minuscule()
    g = Graphe(t)
    enc = Encodeur(g, plongements_aleatoires(t))
    d1 = next(s.cible for s in g.sorties(t.id("polish russian war")) if nom_de_sortie(g, s) == "→publication→")
    d2 = next(s.cible for s in g.sorties(t.id("blind shaft")) if nom_de_sortie(g, s) == "→publication→")
    ex = enc.encoder(Etat("Which film came out first, Polish-Russian War or Blind Shaft?", 1, 1, [], k=0, n_entites=2, decision=True, fins=(d1, d2)),
                     bons_finaux={"entite_2"})
    assert ex.masque.sum() == len(FINALES) and ex.masque[:CASE_REPONDRE + 1].sum() == 0
    case = CASE_REPONDRE + 1 + FINALES.index("entite_2")
    assert ex.justes[case] == 1 and ex.actions[case, -6] == 1.0          # 2009 > 2003 : le signe vaut +1
    q = {"question": "Which film came out first, Polish-Russian War or Blind Shaft?", "answer": "Blind Shaft", "type": "comparison",
         "evidences": [["Polish-Russian War", "publication date", "2009"], ["Blind Shaft", "publication date", "2003"]]}
    entites = [("Polish-Russian War", 1), ("Blind Shaft", 2)]
    assert sous_buts(q, entites) == ["2009", "2003"] and finale_attendue(q, entites) == "entite_2"
    assert finale_attendue({**q, "answer": "yes"}, entites) == "oui"
    q2 = {"evidences": [["A", "director", "X"], ["B", "director", "Y"], ["X", "date of birth", "1900"], ["Y", "date of birth", "1950"]]}
    assert sous_buts(q2, [("A", 1), ("B", 2)]) == ["1900", "1950"]
    assert isinstance(au_test("Who?"), bool)
    # les trois parts : le test est exactement `au_test`, les deux autres se partagent le reste (~10 % / ~70 %)
    questions = [f"Who is the mother of person {i}?" for i in range(5000)]
    parts = [partage(q) for q in questions]
    assert all((p == "test") == au_test(q) for p, q in zip(parts, questions))
    assert 0.08 < parts.count("validation") / 5000 < 0.12 and 0.66 < parts.count("entrainement") / 5000 < 0.74


def test_relations_et_sauts():
    """Le mode `relations` : les sorties groupées en relations (`direct : patient → agent`, `→pays→` à deux cibles), les positions
    (relation, cible) cohérentes avec la liste à plat, la recherche en largeur identique ; les sauts `closest` et `step` offerts comme
    deux relations de plus ; l'imitation à deux niveaux apprend et la marche arrive."""
    t = base_minuscule()
    g = Graphe(t, mode="relations", sauts=True)
    film = t.id("polish russian war")
    rels = g.relations(film)
    noms = {nom_de_relation(g, r): len(r.cibles) for r in rels}
    assert noms["direct : patient → agent"] == 1 and noms["→pays→"] >= 1
    assert [r.genre for r in rels if r.genre in SAUTS] == ["closest", "step"] or [r.genre for r in rels if r.genre in SAUTS] == ["step"] \
        or [r.genre for r in rels if r.genre in SAUTS] == ["closest"]
    for i, s in enumerate(g.sorties(film)):
        ri, ci = g.position(film, i)
        assert rels[ri].cibles[ci] is s
    d = plus_courts_chemins(g, film, But(g, "Małgorzata Braunek"), sorties_fn=g.sorties_directes)
    assert d is not None and d.longueur == 2 and not d.par_saut
    # la décision « apprise » : même id, alias, plongements — sans compose
    enc = Encodeur(g, plongements_aleatoires(t), decision="apprise")
    r1 = t.id("xawery żuławski")
    ex = enc.encoder(Etat("Are A and B the same?", film, film, [], k=0, n_entites=2, decision=True, fins=(r1, r1)), bons_finaux={"oui"})
    case = CASE_REPONDRE + 1
    assert ex.actions[case, -5] == 1.0 and ex.actions[case + 1, -5] == 1.0           # le même id
    assert np.abs(ex.actions[case, :DIM]).sum() > 0                                  # le plongement du nœud d'arrêt
    # l'imitation à deux niveaux
    question = "Who is the mother of the director of film Polish-Russian War?"
    exemples = exemples_de_demonstration(enc, question, d, k=0, n_entites=1)
    assert len(exemples) >= 3 and any(len(e.sorties) > 0 and isinstance(e.sorties[0], Relation) for e in exemples)
    torch.manual_seed(0)
    reseau = ReseauMarcheur(enc.n_roles, d=64, couches=1)
    lot = next(lots(exemples, len(exemples), "cpu"))
    opt = torch.optim.AdamW(reseau.parameters(), lr=3e-3)
    reseau.train()
    for _ in range(80):
        opt.zero_grad()
        perte = perte_cases_justes(reseau(*lot[:8]), lot[8])
        perte.backward()
        opt.step()
    reseau.eval()
    assert float(perte_cases_justes(reseau(*lot[:8]), lot[8])) < 0.3
    m = Marcheur(g, enc, reseau)
    with torch.no_grad():
        r = m.repondre_lot([(question, None, [("Polish-Russian War", film)])])[0]
    assert r.texte == "małgorzata braunek" and r.marches[0].relations_vues > 0


def test_demo_guidee_par_les_preuves():
    """La démonstration guidée : un plus court chemin par bond de la chaîne de preuves, mis bout à bout ; rien si un bond manque ; la
    chaîne lue depuis les preuves de 2Wiki."""
    from intellect.marcheur import chaine_de_preuves, demo_guidee
    t = base_minuscule()
    g = Graphe(t, mode="relations")
    film = t.id("polish russian war")
    q = {"question": "Who is the mother of the director of film Polish-Russian War (Film)?", "answer": "Małgorzata Braunek", "type": "compositional",
         "evidences": [["Polish-Russian War", "director", "Xawery Żuławski"], ["Xawery Żuławski", "mother", "Małgorzata Braunek"]]}
    chaine = chaine_de_preuves(q, "Polish-Russian War (Film)")
    assert chaine == [("director", "Xawery Żuławski"), ("mother", "Małgorzata Braunek")]
    d = demo_guidee(g, film, chaine)
    assert d is not None and d.longueur == 2 and d.buts == {t.id("małgorzata braunek")}
    assert d.roles(g) == "patient→agent(direct) · enfant→parent(parent)"
    assert all(_arrivee_ok for _arrivee_ok in [len(c) == 2 for c in d.chemins])
    assert set(d.bons) == {film, t.id("xawery żuławski")}
    assert demo_guidee(g, film, [("director", "Li Yang")]) is None            # un bond sans chemin : pas de démonstration
    assert demo_guidee(g, film, [("director", "Xawery Żuławski")]).longueur == 1
    assert demo_guidee(g, film, []).longueur == 0                             # chaîne vide : le départ est le but


def test_faisceau_verificateur_et_refus():
    """Le faisceau propose plusieurs chemins et garde le plus probable ; le vérificateur entraîné donne un score dans [0, 1] à chaque
    candidat ; sous le seuil, le marcheur refuse ; les liens génériques sont marqués et le voisinage d'une cible dit ce qu'elle offre."""
    from intellect.entrainer_marcheur import candidats_etiquetes, choisir_seuil, entrainer_verificateur
    from intellect.marcheur import ROLES_FAITS, VOISINAGE_DIM, Candidat
    torch.manual_seed(0)
    t = base_minuscule()
    g = Graphe(t, mode="relations")
    enc = Encodeur(g, plongements_aleatoires(t), decision="apprise")
    film, realisateur = t.id("polish russian war"), t.id("xawery żuławski")
    # le voisinage : le réalisateur offre `naissance` (lien) et il est `agent` d'un événement ; une date n'offre rien
    v = enc.voisinage(realisateur)
    assert v.shape == (VOISINAGE_DIM,) and v[enc.indice_role[t.vocabulary_id("naissance")]] == 1.0
    assert v[VOISINAGE_DIM // 2 + enc.indice_role[t.vocabulary_id("agent")]] == 1.0
    date = next(s.cible for s in g.sorties(realisateur) if nom_de_sortie(g, s) == "→naissance→")
    assert enc.voisinage(date).sum() == 0
    generiques = {nom_de_sortie(g, s) for s in g.toutes_les_sorties(film) if s.generique}
    assert all(nom.strip("→") not in ROLES_FAITS for nom in generiques) and any(s.genre == "lien" and not s.generique for s in g.toutes_les_sorties(realisateur))
    # un réseau entraîné par imitation sur la démonstration du film à la mère, puis le faisceau
    reseau = ReseauMarcheur(enc.n_roles, d=64, couches=1, tetes=4)
    question = "Who is the mother of the director of film Polish-Russian War?"
    demo = plus_courts_chemins(g, film, But(g, "Małgorzata Braunek"))
    exemples = exemples_de_demonstration(enc, question, demo, k=0, n_entites=1)
    optimiseur = torch.optim.Adam(reseau.parameters(), lr=3e-3)
    for _ in range(60):
        for lot in lots(exemples, 8, "cpu"):
            optimiseur.zero_grad()
            perte = perte_cases_justes(reseau(*lot[:8]), lot[8])
            perte.backward()
            optimiseur.step()
    marcheur = Marcheur(g, enc, reseau, faisceau=4)
    r = marcheur.repondre_lot([(question, None, [("Polish-Russian War", film)])])[0]
    assert r.texte == "małgorzata braunek" and len(r.candidats) == 1 and 1 <= len(r.candidats[0]) <= 4
    assert all(isinstance(c, Candidat) for c in r.candidats[0]) and r.candidats[0][0].arret == t.id("małgorzata braunek")
    # le vérificateur : des candidats étiquetés, un entraînement court, des scores dans [0, 1], le seuil
    prepares = [{"question": question, "type": "compositional", "answer": "Małgorzata Braunek", "entites": [("Polish-Russian War", film)], "buts": ["Małgorzata Braunek"], "demos": [None]}]
    groupes = candidats_etiquetes(marcheur, prepares)
    assert groupes and any(any(e) for _, _, e in groupes)
    res = entrainer_verificateur(marcheur, prepares, epoques=3, lot=8)
    assert res["candidats"] == sum(len(l) for _, l, _ in groupes) and reseau.verif_entraine
    r2 = marcheur.repondre_lot([(question, None, [("Polish-Russian War", film)])])[0]
    assert 0.0 <= r2.confiance <= 1.0 and all(0.0 <= c.score <= 1.0 for c in r2.candidats[0])
    seuil, courbe = choisir_seuil(marcheur, prepares)
    assert 0.0 <= seuil < 1.0 and len(courbe) == 20
    marcheur.seuil = 1.0 + 1e-6                   # au-dessus de toute confiance : le marcheur refuse
    r3 = marcheur.repondre_lot([(question, None, [("Polish-Russian War", film)])])[0]
    assert r3.texte is None and r3.raison.startswith("refus")


def test_alias_gratuit():
    """Changer de graphie ne coûte pas un pas : les sorties d'un alias sont offertes au nœud, marquées `via_alias` ; sans l'option, non."""
    t = base_minuscule()
    ing = __import__("ingestion.vers_takalaya", fromlist=["Ingestion"]).Ingestion(t)
    xz = t.id("xawery żuławski")
    alias = t.intern("x. żuławski")
    t.accumulate(xz, t.role("alias"), alias, 1)                       # « x. żuławski » est une autre graphie du réalisateur
    t.accumulate(alias, t.role("lieu_mort"), t.intern("kraków"), 1)              # un fait écrit sur l'autre graphie seulement
    g = Graphe(t, mode="relations")
    noms = {nom_de_sortie(g, s) for s in g.toutes_les_sorties(xz)}
    assert "≈→lieu_mort→" in noms and "→alias→" in noms
    assert all(not (s.via_alias is not None and s.role == g.role_alias) for s in g.toutes_les_sorties(xz))
    g0 = Graphe(t, mode="relations", alias_gratuit=False)
    assert "≈→lieu_mort→" not in {nom_de_sortie(g0, s) for s in g0.toutes_les_sorties(xz)}
    d = plus_courts_chemins(g, t.id("polish russian war"), But(g, "Kraków"))
    assert d is not None and d.longueur == 2 and d.roles(g) == "patient→agent(direct) · ≈→lieu_mort→"


# ───────────────────────────── les démonstrations guidées réparées (26 octobre 2026) ─────────────────────────────

def test_chaine_de_preuves_noms_ecrits_autrement():
    """La chaîne se lit de proche en proche même quand 2Wiki écrit le sujet d'un fait autrement que l'objet du précédent ou que le
    titre ; deux rangs différents ne se confondent pas ; une valeur d'un mot ne se prolonge pas dans le titre de l'autre entité ; à une
    entité, les preuves dans leur ordre quand les noms ne se lisent pas, et la chaîne s'arrête sur la réponse."""
    from intellect.marcheur import chaine_de_la_question, chaine_de_preuves, ressemblance_de_noms
    q = {"answer": "Louis, Grand Dauphin", "evidences": [["Maria Luisa of Savoy", "spouse", "Philip V"],
                                                          ["Philip V of Spain", "father", "Louis, Grand Dauphin"]]}
    assert chaine_de_preuves(q, "Maria Luisa of Savoy") == [("spouse", "Philip V"), ("father", "Louis, Grand Dauphin")]
    q = {"answer": "London", "evidences": [["Clara Anastasia Novello", "father", "Vincent Novello"], ["Vincent Novello", "place of birth", "London"]]}
    assert chaine_de_preuves(q, "Clara Novello") == [("father", "Vincent Novello"), ("place of birth", "London")]
    assert ressemblance_de_noms("Albert G. Simms", "Albert Gallatin Simms") == 1
    assert ressemblance_de_noms("Lady Margaret Beaufort", "Margaret Beaufort, Countess of Richmond") == 1
    assert ressemblance_de_noms("Arthur Gore, 1st Earl of Arran", "Arthur Gore, 2nd Earl of Arran") == 0
    assert ressemblance_de_noms("Polish-Russian War (film)", "Polish-Russian War") == 2
    q = {"answer": "yes", "evidences": [["My Father's Happy Years", "director", "Sándor Simó"], ["Hungarian Rhapsody (1979 film)", "director", "Miklós Jancsó"],
                                        ["Sándor Simó", "country of citizenship", "Hungarian"], ["Miklós Jancsó", "country of citizenship", "Hungarian"]]}
    assert chaine_de_preuves(q, "My Father's Happy Years") == [("director", "Sándor Simó"), ("country of citizenship", "Hungarian")]
    assert sous_buts(q, [("My Father's Happy Years", 1), ("Hungarian Rhapsody (1979 film)", 2)]) == ["Hungarian", "Hungarian"]
    # Charles VII de Naples et Charles III d'Espagne sont le même roi : les noms ne se lisent pas, l'ordre des preuves si
    q = {"answer": "Philip V", "evidences": [["Ferdinand I of the Two Sicilies", "father", "Charles VII of Naples"], ["Charles III of Spain", "father", "Philip V"]]}
    assert chaine_de_preuves(q, "Ferdinand I of the Two Sicilies") == [("father", "Charles VII of Naples")]
    assert chaine_de_la_question(q, "Ferdinand I of the Two Sicilies", deux=False) == [("father", "Charles VII of Naples"), ("father", "Philip V")]
    q = {"answer": "Vincent Novello", "evidences": [["Clara Novello", "father", "Vincent Novello"], ["Vincent Novello", "place of birth", "London"]]}
    assert chaine_de_la_question(q, "Clara Novello", deux=False) == [("father", "Vincent Novello")]


def test_but_trois_niveaux():
    """Le tiret vaut une espace dès le niveau exact ; « davao city » ne vaut pour « Davao » qu'au niveau large ; « ricky davao » (un nom
    qui finit par l'attendu) au niveau par défaut, jamais à l'exact."""
    t = base_minuscule()
    g = Graphe(t)
    rg, ville, acteur = t.intern("alain robbe grillet"), t.intern("davao city"), t.intern("ricky davao")
    assert But(g, "Alain Robbe-Grillet", "exact")(rg)
    assert not But(g, "Davao", "exact")(ville) and not But(g, "Davao")(ville) and But(g, "Davao", "large")(ville)
    assert But(g, "Davao")(acteur) and not But(g, "Davao", "exact")(acteur)
    assert But(g, "22 December 1971", "exact")(next(s.cible for s in g.sorties(t.id("xawery żuławski")) if nom_de_sortie(g, s) == "→naissance→"))


def test_relations_la_coupure_garde_les_faits():
    """Au-delà de `r_max` relations, les liens de fait passent avant les liens génériques : `→lieu_naissance→` (compte 1) reste offert
    derrière cinq rôles génériques plus comptés."""
    t = base_minuscule()
    n = t.intern("david lynch")
    for i, role in enumerate(["agent", "patient", "attribut", "qualifie", "complement"]):
        t.accumulate(n, t.role(role), t.intern(f"verbe {i}"), 5)
    t.accumulate(n, t.role("lieu_naissance"), t.intern("missoula montana"), 1)
    g = Graphe(t, mode="relations", r_max=3)
    noms = [nom_de_relation(g, r) for r in g.relations(n)]
    assert len(noms) == 3 and "→lieu_naissance→" in noms
    d = plus_courts_chemins(g, n, But(g, "Missoula, Montana"), sorties_fn=g.sorties_directes)
    assert d is not None and d.longueur == 1


def test_demo_guidee_le_bon_noeud_d_arrivee():
    """Le premier bond arrive sur deux nœuds (« björk » par le nom exact, « icelandic musician björk » par le niveau large) ; seul le second
    porte le fait suivant : la démonstration part de lui, et ses bonnes sorties ne mènent plus à l'autre."""
    from intellect.marcheur import demo_guidee
    t = base_minuscule()
    chanson, exact, long_ = t.intern("pluto song"), t.intern("björk"), t.intern("icelandic musician björk")
    t.accumulate(chanson, t.role("membre"), exact, 2)
    t.accumulate(chanson, t.role("epoux"), long_, 1)
    t.accumulate(long_, t.role("lieu_naissance"), t.intern("reykjavík"), 1)
    g = Graphe(t, mode="relations")
    d = demo_guidee(g, chanson, [("performer", "Björk"), ("place of birth", "Reykjavík")])
    assert d is not None and d.longueur == 2 and d.buts == {t.id("reykjavík")}
    assert {g.sorties(chanson)[i].cible for i in d.bons[chanson]} == {long_}
    assert all(g.sorties(c[0][0])[c[0][1]].cible == long_ for c in d.chemins)
    assert demo_guidee(g, chanson, [("performer", "Björk")]).buts == {exact}      # seul, le bond garde le nom exact


def test_depart_frontieres_de_mot_et_finale_a_parenthese():
    """Un titre court n'est pas pris dans un mot de la question ; la finale reconnaît une réponse qui garde sa parenthèse."""
    assert Depart.titres_dans("Which film was released more recently, The Matriarch or Le Donk?", ["LE", "The Matriarch", "Le Donk"]) == ["The Matriarch", "Le Donk"]
    assert Depart.titres_dans("Do the movies Alpha and Beta originate from the same country?", ["Movie (disambiguation)", "Alpha"]) == ["Alpha"]
    q = {"answer": "1990-Sick (Get 'Em All)"}
    assert finale_attendue(q, [("1990-Sick (Get 'Em All)", 1), ("Who's Laughing Now (song)", 2)]) == "entite_1"
