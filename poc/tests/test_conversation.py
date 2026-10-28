"""Vérifie le plan 2 (PLAN-REFLEXION §13) : la conversation rangée dans takalaya (`intellect/conversation.py`), les options de l'exécuteur
de 2Wiki (chemins de calque, requêtes génériques, faits écrits), le lecteur générique sur une petite base de code faite à la main, et la
fenêtre qui garde la question (`interaction_modele.fenetre_du_texte`, `interaction_entrainer.exemples_d_un_texte`)."""
from __future__ import annotations

from base_interaction import base_et_executeur

from intellect.conversation import Memoire
from intellect.requetes import Executeur, Lecteur, Session


def test_un_fait_dit_au_tour_1_se_relit_au_tour_20_et_la_base_ne_le_voit_pas():
    """« my sister = Paule » au tour 1, 18 tours sans rapport, la question au tour 20 : `rappeler` rend le fait du tour 1 avec son chemin
    de calque et son exécuteur ; la base ne contient aucun fait de la conversation (tout est dans la version)."""
    mem = Memoire()
    c = mem.ouvrir()
    c.nouveau_tour()
    c.affirmer("my sister", "Paule")
    for k in range(18):
        c.nouveau_tour()
        c.ecrire("calcul", "compare", requête=f"compare #{k} #{k + 1}", résultat="<")
    c.nouveau_tour()
    assert c.tour == 20
    trouves = c.rappeler("my sister")
    assert [f.rendu() for f in trouves] == ["@1 [conversation › tour 1 · user] my sister = Paule"]
    assert mem.m.calque_members(c.calque, None) == []
    assert len(c.faits()) == 19


def test_la_correction_passe_devant_et_le_rembobinage_la_retire():
    """Paule (tour 1), puis « Actually … Paulette » (tour 3) : le rappel rend Paulette d'abord (le tour le plus récent). Rembobiner à la
    fin du tour 2 retire Paulette ; le tour suivant s'ouvre au numéro 3."""
    c = Memoire().ouvrir()
    c.nouveau_tour()
    c.affirmer("my sister", "Paule")
    c.nouveau_tour()
    c.affirmer("my cat", "Mistigri")
    c.nouveau_tour()
    c.affirmer("my sister", "Paulette")
    c.nouveau_tour()
    assert [f.parties["valeur"] for f in c.rappeler("my sister")] == ["Paulette", "Paule"]
    assert [f.tour for f in c.rappeler("my sister")] == [3, 1]
    c.rembobiner(2)
    assert [f.parties["valeur"] for f in c.rappeler("my sister")] == ["Paule"]
    assert c.nouveau_tour() == 3
    assert [f.parties["valeur"] for f in c.rappeler("my cat")] == ["Mistigri"]


def test_deux_conversations_ne_se_voient_pas():
    """Deux conversations d'une même base : chacune sa version ; un fait de l'une n'est pas relu dans l'autre."""
    mem = Memoire()
    a, b = mem.ouvrir(), mem.ouvrir()
    a.nouveau_tour()
    b.nouveau_tour()
    a.affirmer("my dog", "Rex")
    assert b.rappeler("my dog") == []
    assert [f.parties["valeur"] for f in a.rappeler("my dog")] == ["Rex"]


def test_l_executeur_ecrit_ses_resultats_et_le_tour_suivant_les_relit():
    """Plan 2 sur la base minuscule : la valeur rendue porte son chemin (« [2wiki] ») ; le `follow` est écrit comme fait du tour ; au tour
    suivant (repères oubliés), `recall director` le relit et rend le réalisateur citable ; `follow` repart de lui."""
    base, ex0 = base_et_executeur()
    ex = Executeur(base, ex0.graphies, titres=[], chemins=True, generiques=True)
    s = Session(conversation=Memoire().ouvrir())
    s.nouveau_tour()
    film = ex.executer("resolve Polish-Russian War", s).valeurs[0]
    r = ex.executer(f"follow {film.repere} director", s)
    assert r.texte.startswith(f"{r.valeurs[0].repere} [2wiki] Xawery Żuławski (")
    s.nouveau_tour()
    assert r.valeurs[0].repere not in s.reperes                # la fenêtre ne garde pas le tour précédent
    rappel = ex.executer("recall director", s)
    assert rappel.texte.startswith("@1 [conversation › tour 1 · follow] ")
    assert "· director · " in rappel.texte and rappel.valeurs[0].noeud == r.valeurs[0].noeud
    mere = ex.executer(f"follow {rappel.valeurs[0].repere} mother", s)
    assert mere.valeurs[0].texte == "Małgorzata Braunek"
    note = ex.executer("note my sister = Paule", s)
    assert note.texte == "@3 [conversation › tour 2 · user] my sister = Paule"


def test_sans_les_options_les_sorties_d_avant():
    """Sans `chemins` ni `generiques` (le pilote, l'ancien modèle) : le rendu d'avant, et une requête générique est une erreur."""
    _, ex = base_et_executeur()
    s = Session()
    film = ex.executer("resolve Polish-Russian War", s).valeurs[0]
    assert "[" not in film.rendu()
    assert ex.executer(f"exits {film.repere}", s).erreur


def test_exits_et_follow_generique_sur_la_prose():
    """`exits` rend les sorties réelles du film (dont `direct/patient/agent`) ; `follow` de cette sortie rend le réalisateur, sans la
    table de 2Wiki."""
    base, ex0 = base_et_executeur()
    ex = Executeur(base, ex0.graphies, titres=[], chemins=True, generiques=True)
    s = Session()
    film = ex.executer("resolve Polish-Russian War", s).valeurs[0]
    sorties = ex.executer(f"exits {film.repere}", s).texte
    assert "direct/patient/agent" in sorties
    r = ex.executer(f"follow {film.repere} direct/patient/agent", s)
    assert r.valeurs[0].texte == "Xawery Żuławski" and not r.erreur
    assert ex.executer(f"follow {film.repere} mothr", s).texte == 'error: unknown relation "mothr"'


def _petite_base_de_code():
    """Un projet `p` : `pkg/a.py` définit `f` ; `tests/test_a.py` définit `test_f`, qui appelle `f` ; un calque racine `résultats`
    contient le fait « test_f : réussi »."""
    import takalaya
    from ingestion.vers_takalaya import FAMILLES
    m = takalaya.Takalaya("en", **FAMILLES)
    sch = m.declare_schema("schéma:essai")
    t = {n: m.declare_type(sch, n) for n in ("projet", "dossier", "fichier", "fonction", "appel", "résultat_de_test", "tâche")}
    r = {n: m.declare_role(sch, n) for n in ("appelle", "test", "verdict")}
    projet = m.create_calque(None, t["projet"], "p")
    pkg = m.create_calque(projet, t["dossier"], "pkg")
    a = m.create_calque(pkg, t["fichier"], "a.py")
    f = m.create_calque(a, t["fonction"], "f")
    m.intern_in_calque(f, "x", None)
    tests = m.create_calque(projet, t["dossier"], "tests")
    ta = m.create_calque(tests, t["fichier"], "test_a.py")
    test_f = m.create_calque(ta, t["fonction"], "test_f")
    appel, _ = m.compound_in(test_f, t["appel"], [], 1)
    m.accumulate(appel, r["appelle"], f, 1)
    resultats = m.create_calque(None, t["tâche"], "résultats")
    m.compound_in(resultats, t["résultat_de_test"], [(r["test"], test_f), (r["verdict"], m.intern("réussi"))], 1)
    return m, f, test_f


def test_le_lecteur_croise_le_code_et_les_resultats():
    """La question à deux calques sur la petite base : le fichier par son chemin, la fonction par la portée, ses appelants sous `tests`, le
    fait du test dans le calque des résultats ; chaque nœud rendu porte son chemin de calque (sans la racine muette `p`)."""
    m, f, test_f = _petite_base_de_code()
    lec = Lecteur(m, "p", racines_muettes={"p"})
    s = Session()
    fichier = lec.executer("resolve pkg/a.py", s)
    assert fichier.texte == f"{fichier.valeurs[0].repere} [pkg › a.py] fichier"
    fonction = lec.executer(f"resolve f in {fichier.valeurs[0].repere}", s)
    assert fonction.texte == f"#{f} [pkg › a.py › f] fonction"
    appelants = lec.executer(f"callers #{f} in tests", s)
    assert appelants.texte == f"#{test_f} [tests › test_a.py › test_f] fonction"
    faits = lec.executer(f"facts #{test_f} in résultats", s)
    assert "verdict=réussi" in faits.texte or "réussi" in faits.texte
    assert faits.texte.split()[1] == "[résultats]"
    assert lec.executer(f"callers #{f} in nulle/part", s).texte == 'error: unknown calque "nulle/part"'
    assert lec.executer("callers #999999", s).erreur == "repère inconnu"


def test_la_fenetre_garde_la_question():
    """Un tour plus long que la fenêtre perd ses échanges les plus anciens, jamais sa question ; un tour court est lu tel quel ; à
    l'entraînement, chaque cible a la fenêtre que le modèle aurait à ce pas."""
    from intellect.interaction_entrainer import exemples_d_un_texte
    from intellect.interaction_modele import apprendre_tokeniseur, fenetre_du_texte, masque_de_perte
    import tempfile
    from pathlib import Path
    echange = "<q> follow #12345 director </q> <r> #67890 [2wiki] Quelqu'un De Très Long Nom (3) person </r> "
    texte = "<user> Who is it? </user> " + echange * 12 + "<say> It is someone. </say>"
    with tempfile.TemporaryDirectory() as d:
        tok = apprendre_tokeniseur([texte] * 50, Path(d) / "tok.json", taille=400)
    complet = tok.encode(texte).ids
    fen = fenetre_du_texte(tok, texte, 120)
    assert len(fen) <= 120 and tok.decode(fen, skip_special_tokens=False).startswith("<user> Who is it? </user>")
    assert fenetre_du_texte(tok, "<user> Who? </user> ", 120) == tok.encode("<user> Who? </user> ").ids
    exemples = exemples_d_un_texte(tok, texte, complet, fenetre_max=120)
    assert len(exemples) > 1 and all(len(ids) <= 120 + 40 for ids, _ in exemples)
    cibles = sum(sum(1 for k, x in enumerate(ids) if x == tok.token_to_id("<q>") and m[k]) for ids, m in exemples)
    assert cibles == 12                                          # chaque requête comptée une fois, dans sa fenêtre
    courts = exemples_d_un_texte(tok, "<user> Who? </user> <say> Me. </say>", tok.encode("<user> Who? </user> <say> Me. </say>").ids, 120)
    assert len(courts) == 1 and courts[0][1] == masque_de_perte(courts[0][0], tok)
