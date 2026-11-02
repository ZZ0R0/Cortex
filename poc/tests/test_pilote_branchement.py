"""Les tests du branchement des lectures par lots de takalaya dans le pilote à graphe (PLAN-FUSION, D150 + D155–D159, 2 novembre 2026 ;
`pilote/code_graphe.py` : `LecteurTakalaya`, `VoisinageTakalaya`, `EtatGraphe._lire` ; `reflexion/module.py` et `pilote/code_gel.py` :
`CORTEX_TAKALAYA_REFLEXION`), sur le petit fichier des tests des commits (`test_pilote_commits.AVANT`).

Ce qu'on vérifie :
(1) le calque de travail construit par le voisinage takalaya (`node_lines` + `names` [+ `short_texts`], `neighbors_packed`) a les MÊMES lignes
    et les MÊMES arêtes, dans le même ordre, que celui du voisinage Python (nœud par nœud), sur plusieurs états d'une tâche de commit —
    avant toute écriture, après une lecture, après une écriture (`délier`) qui touche le fichier : les nœuds touchés repassent par
    l'environnement ; et le lecteur a bien lu par lots (quelques appels, pas un par nœud) ;
(2) `LecteurTakalaya.disponible` nomme la voie (« chargée » quand la Takalaya de l'environnement a `node_lines`, « archive » quand seul le
    module `takalaya` importé l'a) ; sans aucune des deux, `voisinage_de` rend le voisinage Python (le repli) ;
(3) `code_gel.module_de_la_reflexion` charge le `.so` que `CORTEX_TAKALAYA_REFLEXION` désigne, et le gelé sinon.
Sautés si le module takalaya de la réflexion ou le tokeniseur du pilote manquent."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_pilote_commits as T  # noqa: E402 — le petit fichier, le module takalaya, les paquets
from test_pilote_code_graphe_corrections import environnement, etat, outils  # noqa: E402, F401 — la fixture et les aides

TRAITS = frozenset({"typee", "graphe", "controle", "valeur_actuelle"})


def _lecteur_possible(env) -> bool:
    from pilote.code_graphe import LecteurTakalaya
    return LecteurTakalaya.disponible(env) is not None


def _etat(outils, env, voie: str):
    os.environ["CORTEX_VOISINAGE"] = voie
    try:
        return etat(outils, env, TRAITS)
    finally:
        del os.environ["CORTEX_VOISINAGE"]


def test_le_calque_par_lots_est_celui_du_voisinage_python(outils):
    from pilote.code_etat import caches_du_pilote
    env = environnement(outils)
    try:
        if not _lecteur_possible(env):
            pytest.skip("ni la Takalaya de l'environnement ni le module takalaya importé n'ont node_lines")
        fichier = env.pile[0].cible
        actions = [None, f"lire #{fichier}", f"ouvrir_sous_tâche modifier_portée #{fichier} partie=compter", f"lire #{fichier}"]
        etats = 0
        for action in actions:
            if action:
                assert env.agir(action).startswith("ok"), action
            e1 = _etat(outils, env, "python")
            if action and action.startswith("ouvrir_sous_tâche"):     # une écriture qui touche le fichier : `délier` sa troisième instruction
                role, partie = env.parties(fichier)[2]
                assert env.agir(f"<op> délier #{fichier} {role} #{partie} </op>").startswith("ok")
                e1 = _etat(outils, env, "python")
            # le voisinage takalaya part de caches vides (le Python a rempli ceux de l'environnement)
            caches = caches_du_pilote(env)
            sauve = caches["base"], caches.get("graphe")
            caches["base"] = {}
            caches.pop("graphe", None)
            env._courts.clear()
            e2 = _etat(outils, env, "takalaya")
            caches["base"] = sauve[0]
            if sauve[1] is not None:
                caches["graphe"] = sauve[1]
            assert e1.lignes() == e2.lignes(), f"lignes différentes après {action}"
            assert e1.aretes() == e2.aretes(), f"arêtes différentes après {action}"
            assert [e.noeud for e in e1.voisins] == [e.noeud for e in e2.voisins]
            etats += 1
        L = caches_du_pilote(env)["lecteur"]
        assert L is not None and L.voie in ("chargée", "archive")
        assert len(L.lignes) >= 20, "le lecteur n'a presque rien lu"
        # par lots : moins d'un appel `node_lines` pour trois nœuds lus, sur toute la tâche
        assert L.appels["node_lines"] * 3 <= len(L.lignes), dict(L.appels)
        assert etats == 4
    finally:
        env.fermer()


def test_la_voie_du_lecteur_et_le_repli(outils, monkeypatch):
    from pilote import code_graphe
    from pilote.code_graphe import LecteurTakalaya, VoisinageEnvironnement, VoisinageTakalaya, voisinage_de
    env = environnement(outils)
    try:
        voie = LecteurTakalaya.disponible(env)
        a_node_lines = hasattr(env.m, "node_lines") and hasattr(env.m, "neighbors_packed")
        assert voie == ("chargée" if a_node_lines else voie)
        if voie == "archive":
            import takalaya
            assert hasattr(takalaya.Archive, "node_lines")
        obs = env.observer()
        e = code_graphe.EtatGraphe.__new__(code_graphe.EtatGraphe)
        e.env, e.lu, e._sources_des_liens = env, lambda n: (False,) * 9, set()
        monkeypatch.setenv("CORTEX_VOISINAGE", "python")
        assert isinstance(voisinage_de(env, e), VoisinageEnvironnement)
        monkeypatch.delenv("CORTEX_VOISINAGE")
        v = voisinage_de(env, e)
        assert isinstance(v, VoisinageTakalaya if voie == "chargée" else VoisinageEnvironnement)
        # sans aucune lecture par lots : le repli Python, et `VoisinageTakalaya` refuse
        monkeypatch.setattr(LecteurTakalaya, "disponible", staticmethod(lambda env: None))
        from pilote.code_etat import caches_du_pilote
        caches_du_pilote(env).pop("lecteur", None)
        assert isinstance(voisinage_de(env, e), VoisinageEnvironnement)
        with pytest.raises(RuntimeError):
            VoisinageTakalaya(env, e)
        caches_du_pilote(env).pop("lecteur", None)
        assert obs["éléments"]
    finally:
        env.fermer()


def test_la_variable_choisit_le_module_de_la_reflexion(monkeypatch):
    from pilote.code_gel import module_de_la_reflexion
    from reflexion import module as M
    monkeypatch.delenv("CORTEX_TAKALAYA_REFLEXION", raising=False)
    assert M.chemin_demande() is None
    gele = module_de_la_reflexion()
    if gele is None:
        pytest.skip("le module takalaya de la réflexion n'est pas construit")
    assert Path(gele.__file__).resolve() == M.CHEMIN.resolve()
    dist = Path(__file__).resolve().parents[2] / "takalaya" / "code" / "target" / "dist" / "libtakalaya.so"
    if not dist.exists():
        pytest.skip("le module dist de takalaya n'est pas construit")
    monkeypatch.setenv("CORTEX_TAKALAYA_REFLEXION", str(dist))
    assert M.chemin_demande() == dist
    courant = module_de_la_reflexion()
    assert Path(courant.__file__).resolve() == dist.resolve()
    assert hasattr(courant.Takalaya, "occurrence_in")
    assert module_de_la_reflexion(lambda: "gelé") is courant or module_de_la_reflexion(lambda: "gelé").__file__ == courant.__file__
    monkeypatch.delenv("CORTEX_TAKALAYA_REFLEXION")
    assert module_de_la_reflexion(lambda: "gelé") == "gelé"


# ═══════════════════════════════ les faits de la version (D155) ═══════════════════════════════

def test_les_faits_de_p4_par_lots_sont_ceux_de_l_environnement(tmp_path_factory):
    """Sur le petit projet de `test_reflexion_p4` (une réparation réelle : après `lancer_tests`, une erreur, ses cadres, ses valeurs locales,
    puis une note), le calque de `EtatGrapheErreurs` par le voisinage takalaya est celui du voisinage Python ; avec la base chargée par le
    module D155 (`CORTEX_TAKALAYA_REFLEXION`), les parties des faits viennent de `version_neighbors` (au plus deux lectures par pas) et sont
    celles de `Environnement.parties_visibles`."""
    import test_reflexion_p4 as P
    from pilote.code_demonstrations import TOKENISEUR
    from pilote.code_etat import Jetons, Vocabulaire, amorcer, caches_du_pilote
    from pilote.code_graphe import LecteurTakalaya, amorcer_graphe
    from pilote.code_graphe_erreurs import EtatGrapheErreurs, amorcer_erreurs
    from pilote.jetons import charger
    from reflexion.environnement import Environnement
    if P.tk is None:
        pytest.skip("le module takalaya de la réflexion n'est pas construit")
    if not TOKENISEUR.exists():
        pytest.skip("le tokeniseur du pilote sur le code manque")
    projet = P.projet.__wrapped__(tmp_path_factory)
    mute, tache, tests = P.reparation(projet, "argument_supprimé")
    env = Environnement(mute, tache, lanceur_de_tests=tests)
    if not _lecteur_possible(env):
        env.fermer()
        pytest.skip("aucune lecture par lots")
    v = Vocabulaire()
    amorcer(v, env)
    amorcer_graphe(v, env)
    amorcer_erreurs(v, env)
    v.geler(2)
    j = Jetons(charger(TOKENISEUR))
    traits = frozenset({"typee", "graphe", "erreurs"})
    try:
        assert not env.agir("lancer_tests").startswith("ok")
        erreurs = env.erreurs_du_cadre.get(env.cadre.calque, [])
        assert erreurs
        assert env.agir(f"noter hypothèse #{env.pile[0].cible} fonction_fautive=tout").startswith("ok")
        for action in (None, f"lire #{erreurs[0]}"):
            if action:
                assert env.agir(action).startswith("ok")
            obs = env.observer()
            os.environ["CORTEX_VOISINAGE"] = "python"
            try:
                e1 = EtatGrapheErreurs(env, obs, v, j, traits)
            finally:
                del os.environ["CORTEX_VOISINAGE"]
            caches = caches_du_pilote(env)
            caches["base"] = {}
            caches.pop("graphe", None)
            env._courts.clear()
            os.environ["CORTEX_VOISINAGE"] = "takalaya"
            try:
                e2 = EtatGrapheErreurs(env, obs, v, j, traits)
            finally:
                del os.environ["CORTEX_VOISINAGE"]
            assert e1.lignes() == e2.lignes() and e1.aretes() == e2.aretes()
            assert e1.indices_de_faits == e2.indices_de_faits and len(e1.indices_de_faits) >= 3
            # le trait `noms` : les mêmes paires `même_nom` par `cle_de_nom` (Python) et par la clé de takalaya (D151 + D156), les faits compris
            # (la valeur locale `nom = …` et le paramètre de même nom)
            os.environ["CORTEX_VOISINAGE"] = "python"
            try:
                n1 = EtatGrapheErreurs(env, obs, v, j, traits | {"noms"})
            finally:
                del os.environ["CORTEX_VOISINAGE"]
            os.environ["CORTEX_VOISINAGE"] = "takalaya"
            try:
                n2 = EtatGrapheErreurs(env, obs, v, j, traits | {"noms"})
            finally:
                del os.environ["CORTEX_VOISINAGE"]
            paires = lambda e: {frozenset((e.noeud_de_la_ligne(s), e.noeud_de_la_ligne(t))) for s, t, r, _ in e._aretes if r == "même_nom"}  # noqa: E731
            assert paires(n1) and paires(n1) == paires(n2)
        L = caches_du_pilote(env)["lecteur"]
        assert isinstance(L, LecteurTakalaya)
        if L.m_version is not None:                      # la base chargée par le module D155 : les faits lus par lots
            assert L.appels["version_neighbors"] >= 1
            for f in erreurs:
                assert f in L.parties_de_fait
                assert e2.voisinage.parties_de_fait(f) == env.parties_visibles(f)
                assert e2.voisinage.valeur_de_fait(f, "test") == env.journal.valeur(f, "test")
            note = env.notes[-1]
            assert e2.voisinage.parties_de_fait(note) == env.parties_visibles(note)
        else:
            assert L.appels["version_neighbors"] == 0
    finally:
        env.fermer()


# ═══════════════════════════════ la fourche d'un essai (D158) et les faits morts (D159) ═══════════════════════════════

def _projet_p4(tmp_path_factory):
    import test_reflexion_p4 as P
    if P.tk is None:
        pytest.skip("le module takalaya de la réflexion n'est pas construit")
    return P, P.projet.__wrapped__(tmp_path_factory)


def test_un_essai_part_de_ce_que_la_tache_a_ecrit(tmp_path_factory):
    """`essais` à K = 2 sur une tâche qui a DÉJÀ écrit dans sa version du code (la correction juste, par le joueur du solveur) et posé une
    note : avec `fork_version` (D158), le premier essai (vide) voit le code corrigé — ses tests passent, il est gardé —, le second n'est pas
    joué ; chaque essai voit la note posée avant lui. Sans `fork_version` (le module gelé), `essais` refuse une tâche qui a écrit (le
    comportement d'avant, inchangé)."""
    P, projet = _projet_p4(tmp_path_factory)
    from reflexion.environnement import Environnement, essais, fourche_possible
    from reflexion.solveurs import joueur_de_correction
    mute, tache, tests = P.reparation(projet, "comparaison")
    env = Environnement(mute, tache, lanceur_de_tests=tests)
    try:
        joueur_de_correction(tache, True)(env)                 # la tâche écrit la correction juste dans SA version (essai en cours, non gardé)
        assert env.ouvert.ecritures >= 1
        assert env.agir("noter hypothèse - fonction_fautive=borne").startswith("ok")
        note = env.notes[-1]
        fichier = mute.fichiers["poc/pkg/calc.py"]
        attendu = env.m.render_source(fichier, env.v_code)
        assert attendu == P.CALC
        vus: list[dict] = []

        def joueur_vide(essai):
            vus.append({"texte": essai.m.render_source(fichier, essai.v_code), "écritures": essai.ouvert.ecritures,
                        "notes": list(essai.notes_visibles()), "neufs": dict(essai.neufs), "étapes": (essai.etape, len(essai.gelees))})

        def joueur_lit_la_note(essai):
            vus.append({"note lue": essai.agir(f"lire #{note}")})

        if not fourche_possible(env):
            with pytest.raises(ValueError):
                essais(env, [joueur_vide, joueur_lit_la_note])
            return
        ecritures_avant, etape_avant, neufs_avant = env.ouvert.ecritures, env.etape, dict(env.neufs)
        r = essais(env, [joueur_vide, joueur_lit_la_note])
        assert r["retenu"] == 0 and [e["verdict"] for e in r["essais"]] == ["fait"]            # le second n'est pas joué
        assert vus[0]["texte"] == attendu and vus[0]["écritures"] == ecritures_avant and note in vus[0]["notes"]
        assert vus[0]["neufs"] == neufs_avant and vus[0]["étapes"] == (etape_avant, 0)
        assert env.m.render_source(fichier, env.v_code) == attendu
        assert env.etape == etape_avant + 1 and env.ouvert.ecritures == 0           # l'essai gardé : la version de la tâche, étapes comprises
        # K = 2 où le second lit la note : deux joueurs faux d'abord (le premier essai jette, le second lit la note posée avant le premier)
        env2 = Environnement(mute, tache, lanceur_de_tests=tests)
        try:
            assert env2.agir("noter hypothèse - fonction_fautive=borne").startswith("ok")
            note2 = env2.notes[-1]
            lu: list[str] = []
            r2 = essais(env2, [joueur_de_correction(tache, False), lambda e: lu.append(e.agir(f"lire #{note2}"))], arreter_au_premier=True)
            assert [e["verdict"] for e in r2["essais"]] == ["échec", "échec"] and lu and lu[0].startswith("ok")
        finally:
            env2.fermer()
    finally:
        env.fermer()


def test_rembobiner_retire_les_parties_mortes_des_faits(tmp_path_factory):
    """Une note qui vise un nœud créé par l'essai en cours (`$1`), puis `rembobiner` : la cible de la note est morte (takalaya D159
    `version_dead_parts`, ou `version_exists` sans elle) — `env.morts` la nomme, `env.parties(note)` ne la rend plus, et le voisinage takalaya
    du pilote non plus ; une note qui vise un nœud de la base garde sa cible."""
    P, projet = _projet_p4(tmp_path_factory)
    from pilote.code_etat import caches_du_pilote
    from pilote.code_graphe import LecteurTakalaya, VoisinageTakalaya
    from reflexion.environnement import Environnement
    mute, tache, tests = P.reparation(projet, "comparaison")
    env = Environnement(mute, tache, lanceur_de_tests=tests)
    try:
        fichier = mute.fichiers["poc/pkg/calc.py"]
        assert env.agir(f"lire #{fichier}").startswith("ok")
        assert env.agir(f"<op> créer $1 littéral dans=#{fichier} texte=False sorte=bool </op>").startswith("ok")
        neuf = env.neufs["$1"]
        retour = env.agir("noter hypothèse $1 texte=False")
        if not retour.startswith("ok"):                                 # le module gelé (b25387d) refuse une partie qui vise un nœud de version
            pytest.skip(f"le module ne sait pas viser un nœud de la version du code depuis la tâche (D159) : {retour}")
        morte = env.notes[-1]
        assert env.agir(f"noter étape #{fichier} texte=1").startswith("ok")
        vivante = env.notes[-1]
        assert env.parties(morte) == [("cible", neuf)] and env.parties(vivante) == [("cible", fichier)]
        assert env.agir("rembobiner").startswith("ok")
        assert (morte, env.s.roles["cible"]) in env.morts and (vivante, env.s.roles["cible"]) not in env.morts
        assert env.parties(morte) == [] and env.parties(vivante) == [("cible", fichier)]
        assert env.nom_de(morte) == "hypothèse"                       # la note reste, sans sa cible
        if LecteurTakalaya.disponible(env) == "chargée":
            class E:                                                   # l'état minimal que le voisinage lit
                _sources_des_liens = set()
                def lu(self, n):
                    return (env.est_neuf(n), env.est_calque(n), False, env.type_de(n), 0, 0, None, "", None)
            v = VoisinageTakalaya(env, E())
            v.precharger_faits([morte, vivante])
            if v.L.m_version is not None:
                assert v.parties(morte) == [] and v.parties(vivante) == [("cible", fichier)]
            caches_du_pilote(env).pop("lecteur", None)
    finally:
        env.fermer()
