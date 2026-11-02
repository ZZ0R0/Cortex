"""Les tests de F3 (PLAN-FUSION, `pilote/code_graphe_erreurs.py`) : les faits d'erreur et les notes de P4 comme nœuds du calque de travail.

Sur le petit projet de `test_reflexion_p4` (`pkg/calc.py`, quatre fonctions, un test par fonction), une tâche de réparation réelle (un
argument retiré d'un appel, détecté par les tests) :
(1) après `lancer_tests`, l'erreur de test et ses cadres / valeurs locales sont des nœuds du calque, avec une ligne typée (le symbole
    `type:erreur_de_test` n'est pas l'inconnu, le texte porte l'exception), et les arêtes `erreur` (but → erreur), `cible`, `site`, `cadre`,
    `locale` sont là avec leurs inverses ; après `noter`, la note est un nœud relié au but (`note`) et à sa cible (`cible`) ;
(2) `noter` est une sorte permise du constructeur ; l'action du solveur se relit en clés et se rejoue en décisions (`suivre`), et le texte
    reconstruit est l'action ; toute suite de choix finit sur une action que le masque accepte ;
(3) l'ablation `sans_aretes_de_faits` garde les mêmes lignes et retire exactement les arêtes qui touchent un fait, dans l'état et dans un
    pas de démonstration (`retirer_les_aretes_de_faits`).
Sautés si le module takalaya de la réflexion ou le tokeniseur du pilote manquent.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_reflexion_p4 as P  # noqa: E402 — le petit projet, le module takalaya de la réflexion

pytestmark = P.pytestmark
TRAITS = frozenset({"typee", "graphe", "erreurs"})
projet = P.projet


@pytest.fixture(scope="module")
def outils(projet):
    from reflexion.environnement import Environnement
    from pilote.code_demonstrations import TOKENISEUR
    from pilote.code_etat import Jetons, Vocabulaire, amorcer
    from pilote.code_graphe import amorcer_graphe, roles_d_arete_du_vocabulaire
    from pilote.code_graphe_erreurs import amorcer_erreurs
    from pilote.jetons import charger
    if not TOKENISEUR.exists():
        pytest.skip("le tokeniseur du pilote sur le code manque")
    mute, tache, tests = P.reparation(projet, "argument_supprimé")
    env = Environnement(mute, tache, lanceur_de_tests=tests)
    v = Vocabulaire()
    amorcer(v, env)
    amorcer_graphe(v, env)
    amorcer_erreurs(v, env)
    for cle, valeur in [("fonction_fautive", "tout"), ("argument#1", "valeurs"), ("opérateur", "<")]:
        v.compter_constante(cle, valeur)
        v.compter_constante(cle, valeur)
    v.geler(2)
    env.fermer()
    tok = charger(TOKENISEUR)
    return {"vocabulaire": v, "jetons": Jetons(tok), "roles": roles_d_arete_du_vocabulaire(v.symboles), "tache": tache, "mute": mute, "tests": tests}


def environnement(outils):
    from reflexion.environnement import Environnement
    return Environnement(outils["mute"], outils["tache"], lanceur_de_tests=outils["tests"])


def test_les_faits_d_erreur_et_la_note_sont_des_noeuds_du_calque(outils):
    from pilote.code_etat import C_JETONS, Etat
    from pilote.code_graphe_erreurs import EtatGrapheErreurs
    env = environnement(outils)
    v, j = outils["vocabulaire"], outils["jetons"]
    try:
        assert not env.agir("lancer_tests").startswith("ok")
        erreurs = env.erreurs_du_cadre.get(env.cadre.calque, [])
        assert erreurs, "aucun fait d'erreur écrit par lancer_tests"
        obs = env.observer()
        plat = Etat(env, obs, v, j, frozenset({"typee"}))
        etat = EtatGrapheErreurs(env, obs, v, j, TRAITS)
        assert [e.noeud for e in etat.elements] == [e.noeud for e in plat.elements], "les éléments pointables ne sont plus ceux d'avant"
        lignes = np.array(etat.lignes())
        faits = etat.indices_de_faits
        assert faits and len(faits) == len(set(faits)) and all(0 <= k < lignes.shape[0] for k in faits)
        types = {etat.noeud_de_la_ligne(k): env.type_de(etat.noeud_de_la_ligne(k)) for k in faits}
        assert "erreur_de_test" in types.values() and "cadre_d_erreur" in types.values() and "valeur_locale" in types.values(), types
        # (1a) la ligne d'une erreur : le type est un symbole connu, le texte dit l'exception
        k_erreur = next(k for k in faits if types[etat.noeud_de_la_ligne(k)] == "erreur_de_test")
        assert lignes[k_erreur, 1] == v.id("type:erreur_de_test") and v.id("type:erreur_de_test") > 1
        assert lignes[k_erreur, C_JETONS].any(), "l'erreur n'a aucun jeton de texte"
        exception = env.journal.valeur(erreurs[0], "exception")
        assert exception and set(j(exception, 6)) - {0} <= set(lignes[k_erreur, C_JETONS].tolist()), (exception, lignes[k_erreur, C_JETONS])
        # (1b) les arêtes : but → erreur, erreur → cible / site / cadre#k / locale#k, chaque arête avec son inverse
        aretes = etat.aretes()
        roles = {r for _, _, r, _ in aretes}
        for r in ("arête:erreur", "arête:erreur⁻¹", "arête:cible", "arête:cadre", "arête:cadre⁻¹", "arête:locale", "arête:locale⁻¹"):
            assert r in roles, (r, sorted(roles))
        sortants = {(r, g) for s, t, r, g in aretes if s == k_erreur}
        assert ("arête:cadre", 1) in sortants and ("arête:locale", 1) in sortants and ("arête:cible", 0) in sortants, sortants
        a = etat.aretes_tableau(lambda s: v.id(s))
        assert a[:, 2].min() > 1, "une arête de fait a un rôle inconnu"
        # (1c) après `noter` : la note est un nœud, reliée au but (`note`) et à sa cible (`cible`)
        f = env.pile[0].cible
        assert env.agir(f"noter hypothèse #{f} fonction_fautive={env.nom_de(f)}").startswith("ok")
        obs = env.observer()
        etat = EtatGrapheErreurs(env, obs, v, j, TRAITS)
        note = env.notes[-1]
        k_note = etat._rang(note)
        assert k_note >= 0
        aretes = etat.aretes()
        assert any(t == k_note and r == "arête:note" for _, t, r, _ in aretes), "le but n'est pas relié à sa note"
        assert (k_note, etat._rang(f), "arête:cible", 0) in aretes, "la note n'est pas reliée à sa cible"
        assert np.array(etat.lignes())[k_note, 2] == v.id("note:hypothèse")
    finally:
        env.fermer()


def test_noter_est_une_sorte_du_constructeur_et_se_rejoue(outils):
    from reflexion.solveurs import dans_le_masque
    from pilote.code_demonstrations import constructeur_de
    from pilote.code_etat import cles_de_l_action, suivre
    from pilote.code_graphe_erreurs import EtatGrapheErreurs
    env = environnement(outils)
    v, j = outils["vocabulaire"], outils["jetons"]
    try:
        env.agir("lancer_tests")
        obs = env.observer()
        etat = EtatGrapheErreurs(env, obs, v, j, TRAITS)
        c = constructeur_de(env, etat, TRAITS)
        sortes = c.sortes_permises()
        assert "noter" in sortes and "lire" in sortes and "lancer_tests" not in sortes, sortes
        f = env.pile[0].cible
        # (2a) l'action du solveur, lue en clés puis rejouée
        action = f"noter hypothèse #{f} fonction_fautive={env.nom_de(f)}"
        sorte, cles = cles_de_l_action(env, action)
        assert sorte == "noter" and cles[0] == ("mode", "hypothèse") and cles[1] == ("noeud", f) and cles[-1] == ("fin",), cles
        decisions, raison = suivre(c, sorte, cles)
        assert raison is None, raison
        assert [d.sorte for d, _ in decisions] == ["mode", "cible", "clé", "valeur", "clé"]
        assert c.texte() == action
        # (2b) une note sur l'erreur, avec la valeur d'une constante du train
        erreur = env.erreurs_du_cadre[env.cadre.calque][0]
        action = f"noter valeur_retenue #{erreur} opérateur=<"
        sorte, cles = cles_de_l_action(env, action)
        decisions, raison = suivre(c, sorte, cles)
        assert raison is None, raison
        assert c.texte() == action
        # (2c) toute suite de choix finit sur une action que le masque accepte
        essais = []
        for premier in (True, False):
            c.commencer("noter")
            n = 0
            while (d := c.decision()) is not None and n < 12:
                assert d.candidats, d.sorte
                c.choisir(0 if premier else len(d.candidats) - 1)
                n += 1
            texte = c.texte()
            essais.append((texte, dans_le_masque(env, texte, obs["permis"], obs["éléments"])))
        assert all(ok for _, (ok, _) in essais), essais
        assert all(t.startswith("noter ") for t, _ in essais), essais
        retour = env.agir(essais[0][0])
        assert retour.startswith("ok"), (essais[0][0], retour)
    finally:
        env.fermer()


def test_l_ablation_retire_les_aretes_des_faits_et_rien_d_autre(outils):
    from pilote.code_graphe_erreurs import ABLATION, EtatGrapheErreurs, retirer_les_aretes_de_faits
    env = environnement(outils)
    v, j = outils["vocabulaire"], outils["jetons"]
    try:
        env.agir("lancer_tests")
        f = env.pile[0].cible
        env.agir(f"noter hypothèse #{f} fonction_fautive={env.nom_de(f)}")
        obs = env.observer()
        plein = EtatGrapheErreurs(env, obs, v, j, TRAITS)
        ablate = EtatGrapheErreurs(env, obs, v, j, TRAITS | {f"ablation:{ABLATION}"})
        assert plein.lignes() == ablate.lignes(), "l'ablation change les lignes"
        faits = set(plein.indices_de_faits)
        assert faits == set(ablate.indices_de_faits)
        attendues = [(s, t, r, g) for s, t, r, g in plein.aretes() if s not in faits and t not in faits]
        assert sorted(ablate.aretes()) == sorted(attendues)
        assert len(ablate.aretes()) < len(plein.aretes())
        # le même retrait sur un pas de démonstration (les arêtes en tableau)
        a = plein.aretes_tableau(lambda s: v.id(s))
        b = retirer_les_aretes_de_faits(a, plein.indices_de_faits)
        assert b.shape[0] == len(attendues) and not (np.isin(b[:, 0], list(faits)) | np.isin(b[:, 1], list(faits))).any()
    finally:
        env.fermer()
