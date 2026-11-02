"""Les tests des corrections de la boucle de contrôle du pilote à graphe (PLAN-FUSION « F2 corrections », 2 novembre 2026 ;
`pilote/code_graphe.py`, `pilote/code_etat.py`, `pilote/code_entrainer.py`), sur le petit fichier des tests des commits
(`test_pilote_commits.AVANT` : 14 fonctions, un import, une constante `LIMITE = 3`).

Ce qu'on vérifie :
(1) correction 1 — avec le trait `controle`, après `lire`, `lire`, `délier #fichier corps#3 #n` dans une sous-tâche : la ligne du fichier et
    celle de l'instruction déliée portent `D_ECRIT` ; la ligne d'état porte `sorte:op:délier`, une série de 1 et un total de 1 (en seaux) ;
    des arêtes `écrit` (rang 1) vont de l'état au fichier et à l'instruction, une arête `vu` au fichier ; sans le trait, rien de tout cela
    (les modèles de F2 / F3 / F4 voient ce qu'ils ont appris) ; un second `délier` fait passer la série à 2 ;
(2) correction 2 — dans un `copier` du littéral `3`, le candidat de valeur `3` (la valeur en place) porte le rang 1 avec le trait
    `valeur_actuelle` (celui des démonstrations corrigées) et le rang 0 sans ;
(3) correction 3 — le masque de `délier` ne propose plus le dossier (hors du sous-arbre où la version est posée : le fichier) ; les rôles à
    `au_plus` déjà pleins (`nom` d'une fonction nommée) ne sont plus proposés à `lier` ;
(4) correction 4 — avec le trait `noms`, des arêtes `même_nom` relient les nœuds de même nom du calque, les mêmes paires par le voisinage
    Python et par takalaya D151 (`name_keys` sur l'archive, `VoisinageTakalaya.memes_noms`) ; le mot `compter` du message est relié à la
    fonction `compter`, qui n'est pas dans la fenêtre (un voisin du calque) ;
(5) correction 5 — `code_entrainer.familles_demandees(None)` garde toutes les familles.
Les tests tournent sur l'environnement vivant de la réflexion et son module takalaya (`reflexion/module.py`) ; sautés s'il manque.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_pilote_commits as T  # noqa: E402 — le petit fichier, le module takalaya, les paquets

TRAITS = frozenset({"typee", "graphe"})


@pytest.fixture(scope="module")
def outils():
    from reflexion.environnement import Environnement
    from pilote import code_commits
    from pilote.code_commits_demonstrations import TOKENISEUR, valeurs_du_train, vocabulaire_etendu
    from pilote.code_etat import Jetons
    from pilote.code_graphe import amorcer_graphe
    from pilote.code_texte import alphabet
    from pilote.jetons import charger
    if not TOKENISEUR.exists():
        pytest.skip("le tokeniseur du pilote sur le code manque")
    tk = T.module()
    code_commits.installer_controle_neutre()
    tok = charger(TOKENISEUR)
    monde, preparee = code_commits.monde_de_la_tache(tk, T.tache())
    ops = [o for _, suite in preparee["morceaux"] for o in suite]
    env = Environnement(monde, preparee)
    alpha = alphabet(tok, ["strict", "total_vus", "False", "'x'"], k=16)
    v = vocabulaire_etendu(None, valeurs_du_train([(T.paquet(), ops)] * 25), alpha, env=env)
    v.gele = False
    amorcer_graphe(v, env)
    v.gele = True
    env.fermer()
    return {"tk": tk, "tok": tok, "jetons": Jetons(tok), "alphabet": alpha, "vocabulaire": v}


def environnement(outils):
    from reflexion.environnement import Environnement
    from pilote import code_commits
    monde, preparee = code_commits.monde_de_la_tache(outils["tk"], T.tache())
    return Environnement(monde, preparee)


def etat(outils, env, traits: frozenset):
    from pilote.code_graphe import etat_de
    return etat_de(env, env.observer(), outils["vocabulaire"], outils["jetons"], traits, demande=True)


def aretes_par_role(e, role: str) -> list[tuple]:
    """(nœud source ou texte de l'élément, nœud cible, rang) des arêtes d'un rôle."""
    def noeud(k):
        n = e.noeud_de_la_ligne(k)
        return n if n is not None else (e.elements[k].texte or e.elements[k].ligne[0])
    return [(noeud(s), noeud(t), g) for s, t, r, g in e._aretes if r == role]


def test_l_etat_porte_ce_que_la_version_a_ecrit_et_l_historique(outils):
    from pilote.code_etat import C_DRAPEAUX, SYMBOLES_PAR_ELEMENT, seau
    from pilote.code_graphe import C_REPETITIONS, C_TOTAL_SORTE, D_ECRIT
    env = environnement(outils)
    try:
        fichier = env.pile[0].cible
        env.agir(f"lire #{fichier}")
        assert env.agir(f"ouvrir_sous_tâche modifier_portée #{fichier} partie=compte.py").startswith("ok")
        env.agir(f"lire #{fichier}")
        env.agir(f"lire #{fichier}")
        role, instruction = env.parties(fichier)[2]
        assert env.agir(f"<op> délier #{fichier} {role} #{instruction} </op>") == "ok"
        # avec le trait : le drapeau, l'historique, les arêtes
        e = etat(outils, env, TRAITS | {"controle"})
        assert e._ecrits == {fichier: 1, instruction: 1}
        assert e.elements[e.index_du_noeud[fichier]].ligne[C_DRAPEAUX] & D_ECRIT
        k_instruction = e._rang(instruction)
        assert k_instruction >= 0 and e.lignes()[k_instruction][C_DRAPEAUX] & D_ECRIT
        ligne = e.elements[e._indice_de_l_etat()].ligne
        assert outils["vocabulaire"].symboles[ligne[1]] == "sorte:op:délier"
        assert ligne[1 + SYMBOLES_PAR_ELEMENT + C_REPETITIONS] == seau(1) and ligne[1 + SYMBOLES_PAR_ELEMENT + C_TOTAL_SORTE] == seau(1)
        ecrits = aretes_par_role(e, "écrit")
        assert sorted((t, g) for _, t, g in ecrits) == [(fichier, 1), (instruction, 1)]
        assert (fichier, 1) in [(t, g) for _, t, g in aretes_par_role(e, "vu")]
        # sans le trait : la ligne d'avant, exactement
        e0 = etat(outils, env, TRAITS)
        assert not e0._ecrits and not aretes_par_role(e0, "écrit") and not aretes_par_role(e0, "vu")
        assert not (e0.elements[e0.index_du_noeud[fichier]].ligne[C_DRAPEAUX] & D_ECRIT)
        ligne0 = e0.elements[e0._indice_de_l_etat()].ligne
        assert ligne0[1] == 0 and ligne0[1 + SYMBOLES_PAR_ELEMENT + C_REPETITIONS] == 0
        # un second `délier` : la série monte à 2 — l'état n'est plus un point fixe
        role2, instruction2 = env.parties(fichier)[2]
        assert env.agir(f"<op> délier #{fichier} {role2} #{instruction2} </op>") == "ok"
        e2 = etat(outils, env, TRAITS | {"controle"})
        ligne2 = e2.elements[e2._indice_de_l_etat()].ligne
        assert ligne2[1 + SYMBOLES_PAR_ELEMENT + C_REPETITIONS] == seau(2) and ligne2[1 + SYMBOLES_PAR_ELEMENT + C_TOTAL_SORTE] == seau(2)
        assert set(e2._ecrits) == {fichier, instruction, instruction2}
    finally:
        env.fermer()


def test_la_valeur_en_place_est_marquee_dans_un_copier(outils):
    from pilote.code_demonstrations import constructeur_de
    env = environnement(outils)
    try:
        fichier = env.pile[0].cible
        affectation = next(x for r, x in env.parties(fichier) if env.type_de(x) == "affectation")      # LIMITE = 3
        env.agir(f"lire #{affectation}")
        litteral = next(x for r, x in env.parties(affectation) if env.type_de(x) == "littéral")
        env.agir(f"lire #{litteral}")
        rangs = {}
        for traits in (TRAITS | {"valeur_actuelle"}, TRAITS):
            e = etat(outils, env, traits)
            c = constructeur_de(env, e, traits, outils["alphabet"], outils["tok"])
            c.commencer("op:copier")
            d = c.decision()
            c.choisir(next(i for i, x in enumerate(d.candidats) if x.cle == ("noeud", litteral)))
            d = c.decision()
            c.choisir(next(i for i, x in enumerate(d.candidats) if x.cle == ("attr", "texte")))
            d = c.decision()
            assert d.sorte == "valeur"
            rangs["valeur_actuelle" in traits] = {x.rang for x in d.candidats if x.texte == "3"}
        assert rangs[True] == {1} and rangs[False] == {0}
    finally:
        env.fermer()


def test_le_masque_ne_propose_que_le_sous_arbre_et_les_roles_libres(outils):
    from pilote.code_demonstrations import constructeur_de
    env = environnement(outils)
    try:
        fichier = env.pile[0].cible
        env.agir(f"lire #{fichier}")
        compter = next(x for r, x in env.parties(fichier) if env.nom_de(x) == "compter")
        e = etat(outils, env, TRAITS)
        c = constructeur_de(env, e, TRAITS, outils["alphabet"], outils["tok"])
        dossiers = [n for n in e.visibles if env.type_de(n) == "dossier"]
        assert dossiers and not c.dans_la_version(dossiers[0]) and c.dans_la_version(fichier) and c.dans_la_version(compter)
        # `délier` : le dossier (dont le fichier est une partie) est dans le masque de l'environnement, pas dans celui du pilote
        assert any(str(e.visibles.index(dossiers[0])) == str(k) for k in e.obs["permis"]["délier"])
        c.commencer("op:délier")
        sources = {x.cle[1] for x in c.decision().candidats}
        assert sources == {fichier}
        c.choisir(0)
        liens = e.obs["permis"]["délier"][e.visibles.index(fichier)]            # les parties du fichier que la fenêtre montre
        assert all(c.dans_la_version(x.cle[2]) for x in c.decision().candidats) and len(c.decision().candidats) == len(liens) > 0
        # `lier` : une fonction a déjà son `nom` (au plus 1) : le rôle n'est plus proposé ; `corps` (ordonné, sans borne) l'est
        assert "nom" in c._roles_pleins(compter, c.g.roles["fonction"])
        roles = c._roles_a_lier(compter)
        assert "nom" not in roles and "corps" in roles
    finally:
        env.fermer()


def test_les_memes_noms_et_la_demande_sont_des_aretes(outils):
    env = environnement(outils)
    try:
        fichier = env.pile[0].cible
        env.agir(f"lire #{fichier}")
        f1 = next(x for r, x in env.parties(fichier) if env.nom_de(x) == "f1")
        env.agir(f"lire #{f1}")                       # le paramètre `x` de f1 et sa lecture `x + 1` entrent dans la fenêtre
        traits = TRAITS | {"noms"}
        e = etat(outils, env, traits)
        memes = aretes_par_role(e, "même_nom")
        noms = {e.cle_de_nom(s) for s, _, _ in memes}
        assert "x" in noms and all(e.cle_de_nom(s) == e.cle_de_nom(t) for s, t, _ in memes)
        # la même partition par takalaya D151 (`name_keys` sur l'archive de la base)
        os.environ["CORTEX_VOISINAGE"] = "takalaya"
        try:
            e2 = etat(outils, env, traits)
        finally:
            del os.environ["CORTEX_VOISINAGE"]
        paires = lambda a: {frozenset((s, t)) for s, t, _ in aretes_par_role(a, "même_nom")}  # noqa: E731
        assert paires(e) == paires(e2)
        # le mot `compter` du message → la fonction `compter`, qui n'est pas un élément de la fenêtre
        compter = next(x for r, x in env.parties(fichier) if env.nom_de(x) == "compter")
        assert compter not in e.visibles
        message = aretes_par_role(e, "message")
        assert ("compter", compter, 1) in message and ("compter", compter, 0) in message
        # sans le trait : les arêtes `message` d'avant (vers la fenêtre seulement) et aucune `même_nom`
        e0 = etat(outils, env, TRAITS)
        assert not aretes_par_role(e0, "même_nom") and ("compter", compter, 1) not in aretes_par_role(e0, "message")
    finally:
        env.fermer()


def test_les_familles_par_defaut_sont_toutes():
    from pilote.code_entrainer import familles_demandees
    assert familles_demandees(None) is None and familles_demandees("") is None
    assert familles_demandees("faute,ordre") == {"faute", "ordre"}
