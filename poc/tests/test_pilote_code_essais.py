"""Les tests de P5, la réflexion par essais (`reflexion/solveur_bruite.py`, `pilote/code_essais*.py`), sur le petit projet de
`test_reflexion_p4` (`pkg/calc.py`, quatre fonctions, un test par fonction). Un test par pas du chantier :
(1) le solveur bruité joue un essai FAUX d'abord (test rouge), relit l'erreur, rembobine, puis l'essai juste : deux essais, le texte
    d'origine retrouvé, chaque pas dans le masque ; sans bruit, la trajectoire est celle du solveur de P4 (un essai) ;
(2) la valeur notée est un candidat pointable : après `noter valeur_retenue #site texte=2`, la décision `valeur` du `copier` propose en
    premier `2` porté par la ligne de la note (symbole `note:texte`) ; la démonstration de l'écriture vise la note ; une note dont la valeur est
    déjà dans le code est reliée au nœud qui la porte par une arête `même_valeur` ;
(3) le poids des familles : `ordre_par_famille` (plafond, égal, aucun) rend les comptes attendus, sans retirer de famille ;
(4) la borne d'essais en boucle fermée : `essais_rates` compte les essais ratés ; au-delà de la borne, `PiloteEssais` ne laisse que
    `rembobiner` et `rendre` ;
corrections du rapport P5 §5 :
(a) les pas de l'essai faux sont marqués (`essai faux`) — la descente vers un mauvais site et les écritures fausses, pas le test rouge, la
    relecture ni `rembobiner` ;
(b) un essai raté puis jeté devient un fait `essai_raté{cible, valeur_écrite}` dans le calque, relié au nœud visé, et le masque retire le
    candidat qui referait la même écriture ; l'écriture juste reste possible ;
(c) `rendre fait` n'est proposé qu'après un `lancer_tests` vert ;
(d) la cible d'une note n'est jamais un nœud neuf de la version du code quand le module takalaya ne sait pas l'écrire (d'avant D159).
Sautés si le module takalaya de la réflexion ou le tokeniseur du pilote manquent.
"""

from __future__ import annotations

import random
import sys
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_reflexion_p4 as P  # noqa: E402 — le petit projet, le module takalaya de la réflexion

pytestmark = P.pytestmark
projet = P.projet


@pytest.fixture(scope="module")
def outils():
    from pilote.code_demonstrations import TOKENISEUR
    from pilote.code_etat import Jetons, Vocabulaire
    from pilote.code_essais import vocabulaire_etendu
    from pilote.jetons import charger
    vocabulaire = Path(__file__).resolve().parents[1] / "data" / "jeux" / "pilote" / "code-v3-graphe" / "vocabulaire.json"
    if not TOKENISEUR.exists() or not vocabulaire.exists():
        pytest.skip("le tokeniseur du pilote ou le vocabulaire des démonstrations F3 manque")
    return {"vocabulaire": vocabulaire_etendu(Vocabulaire.lire(vocabulaire)), "jetons": Jetons(charger(TOKENISEUR))}


def test_le_solveur_bruite_joue_un_essai_rate_puis_le_juste(projet):
    from reflexion.environnement import Environnement
    from reflexion.solveurs import Enregistreur
    from pilote.code_essais import solveur_bruite
    SB = solveur_bruite()
    mute, tache, tests = P.reparation(projet, "comparaison")
    trajectoires = {}
    for forcer in (True, False):
        env = Environnement(mute, tache, lanceur_de_tests=tests)
        rec = Enregistreur(env, avec_fenetres=False)
        try:
            bilan = SB.solveur_reparation_bruite(rec, tache, forcer=forcer)
            actions = [p["action"] for p in rec.pas]
            assert env.verdict == "fait" and bilan["fini"] == "fait", bilan
            assert all(p["dans_le_masque"] for p in rec.pas), [(p["action"], p["raison"]) for p in rec.pas if not p["dans_le_masque"]]
            assert env.m.render_source(mute.fichiers["poc/pkg/calc.py"], env.v_code) == P.CALC
            trajectoires[forcer] = (actions, bilan)
        finally:
            env.fermer()
    actions, bilan = trajectoires[True]
    assert SB.essais_d_une_trajectoire(actions) == 2 and bilan["bruitée"] and [e["verdict"] for e in bilan["essais"]] == ["échec", "ok"]
    # après le test rouge du premier essai : l'erreur est relue, puis l'essai est jeté, puis la valeur juste est notée
    k = [i for i, a in enumerate(actions) if a == "lancer_tests"][1]
    assert actions[k + 1].startswith("lire #") and actions[k + 2] == "rembobiner", actions[k:k + 4]
    assert any(a.startswith("noter valeur_retenue") for a in actions[k + 2:]) and actions[-1] == "rendre fait"
    actions_sans, bilan_sans = trajectoires[False]
    assert SB.essais_d_une_trajectoire(actions_sans) == 1 and not bilan_sans["bruitée"] and len(actions_sans) < len(actions)
    assert SB.bruitee("x", 0.5) == SB.bruitee("x", 0.5) and not SB.bruitee("x", 0.0) and SB.bruitee("x", 1.0)


def test_la_valeur_notee_est_un_candidat_pointable_et_reliee(projet, outils):
    from reflexion.environnement import Environnement
    from reflexion.solveurs import Enregistreur, aller_a
    from pilote.code_essais import TRAITS, ConstructeurEssais, EnregistreurEssais, EtatGrapheEssais, solveur_bruite
    v, j = outils["vocabulaire"], outils["jetons"]
    mute, tache, tests = P.reparation(projet, "constante")
    site, ancien, actuel = tache["vérité"]["site"], tache["mutation"]["ancien"], tache["mutation"]["nouveau"]
    env = Environnement(mute, tache, lanceur_de_tests=tests)
    try:
        env.agir("lancer_tests")
        aller_a(Enregistreur(env, avec_fenetres=False), site)
        # (2a) la valeur notée (celle à remettre, absente du code) est le premier candidat de `valeur / attr:texte`, portée par la note
        assert env.agir(f"noter valeur_retenue #{site} texte={ancien}").startswith("ok")
        obs = env.observer()
        etat = EtatGrapheEssais(env, obs, v, j, TRAITS)
        note = env.notes[-1]
        c = ConstructeurEssais(env, etat)
        c.commencer("op:copier")
        for cle in (("noeud", site), ("attr", "texte")):
            d = c.decision()
            c.choisir(next(i for i, x in enumerate(d.candidats) if x.cle == cle))
        d = c.decision()
        assert d.sorte == "valeur" and d.candidats[0].texte == ancien and d.candidats[0].symbole == "note:texte"
        assert d.candidats[0].element == etat._rang(note) >= 0
        assert not any(s == etat._rang(note) for s, _, r, _ in etat.aretes() if r == "arête:même_valeur"), "la valeur à remettre n'est pas dans le code"
        # (2b) une note dont la valeur est déjà écrite (la valeur actuelle du littéral) est reliée au littéral par `même_valeur`
        assert env.agir(f"noter à_vérifier #{site} texte={actuel}").startswith("ok")
        etat = EtatGrapheEssais(env, obs := env.observer(), v, j, TRAITS)
        k_note, k_site = etat._rang(env.notes[-1]), etat._rang(site)
        assert (k_note, k_site, "arête:même_valeur", 0) in etat.aretes() and (k_site, k_note, "arête:même_valeur⁻¹", 0) in etat.aretes()
    finally:
        env.fermer()
    # (2c) la démonstration : l'écriture du solveur vise la note (la valeur notée est aussi celle écrite, et la note est en tête)
    env = Environnement(mute, tache, lanceur_de_tests=tests)
    rec = EnregistreurEssais(env, tache, v, j, TRAITS)
    try:
        solveur_bruite().solveur_reparation_bruite(rec, tache, forcer=False)
        copies = [p for p in rec.pas if p["action"].startswith("<op> copier") and not p["exclu"]]
        assert copies and all(any(s == "note:texte" for _, syms in p["notes pointées"] for s in syms) for p in copies), \
            [(p["action"], p["notes pointées"], p["exclu"]) for p in rec.pas if p["action"].startswith("<op> copier")]
        assert not [p for p in rec.pas if p["exclu"]], [(p["action"], p["exclu"]) for p in rec.pas if p["exclu"]]
        assert [p["essai"] for p in rec.pas][-1] == 1 and env.verdict == "fait"
    finally:
        env.fermer()


def test_l_ordre_par_famille():
    from pilote.code_essais_entrainer import ordre_par_famille
    familles = ["a"] * 1000 + ["b"] * 100 + ["c"] * 10
    tout = ordre_par_famille(familles, "aucun", random.Random(0))
    assert sorted(tout) == list(range(1110))
    plafond = Counter(familles[k] for k in ordre_par_famille(familles, "plafond:200", random.Random(0)))
    assert plafond == {"a": 200, "b": 100, "c": 10}
    deux = ordre_par_famille(familles, "plafond:200", random.Random(1))
    assert {familles[k] for k in deux} == {"a", "b", "c"} and set(k for k in deux if familles[k] == "a") != set(k for k in tout[:200])
    egal = Counter(familles[k] for k in ordre_par_famille(familles, "egal", random.Random(0)))
    assert egal == {"a": 370, "b": 370, "c": 370}                      # 1110 // 3, avec remise pour b et c
    assert ordre_par_famille(familles, "egal", random.Random(0)) == ordre_par_famille(familles, "egal", random.Random(0))
    with pytest.raises(ValueError):
        ordre_par_famille(familles, "tiers", random.Random(0))


def test_la_borne_d_essais_en_boucle_fermee(projet, outils):
    from reflexion.environnement import Environnement
    from reflexion.solveurs import Enregistreur, aller_a, faire_toutes
    from pilote.code_essais import TRAITS, PiloteEssais, essais_rates, etat_de_essais, solveur_bruite
    SB = solveur_bruite()
    v, j = outils["vocabulaire"], outils["jetons"]
    mute, tache, tests = P.reparation(projet, "comparaison")
    site = tache["vérité"]["site"]
    faux = SimpleNamespace(r=None, v=v, j=j, traits=TRAITS, rapide=None, alphabet=None, tok=None, graphe=True)
    env = Environnement(mute, tache, lanceur_de_tests=tests)
    try:
        rec = Enregistreur(env, avec_fenetres=False)
        rec.faire("lancer_tests")
        assert essais_rates(env) == 0
        aller_a(rec, site)
        faire_toutes(rec, SB.ops_de_correction_essais(env, tache, tache["mutation"], site, 1, False))
        assert not rec.faire("lancer_tests").startswith("ok") and essais_rates(env) == 1
        obs = env.observer()
        libre = PiloteEssais(SimpleNamespace(**vars(faux)), None).constructeur_de(env, etat_de_essais(env, obs, v, j, TRAITS)).sortes_permises()
        borne = PiloteEssais(SimpleNamespace(**vars(faux)), 1).constructeur_de(env, etat_de_essais(env, obs, v, j, TRAITS)).sortes_permises()
        assert "lire" in libre and "op:copier" in libre
        assert set(borne) <= {"rembobiner", "rendre"} and "rembobiner" in borne, borne
        rec.faire("rembobiner")
        assert essais_rates(env) == 1                                   # un essai jeté reste un essai raté
        large = PiloteEssais(SimpleNamespace(**vars(faux)), 2).constructeur_de(env, etat_de_essais(env, env.observer(), v, j, TRAITS)).sortes_permises()
        assert "lire" in large
    finally:
        env.fermer()


def test_a_les_pas_de_l_essai_faux_sont_marques(projet, outils):
    from reflexion.environnement import Environnement
    from pilote.code_essais import TRAITS_CORRIGES, EnregistreurEssais, solveur_bruite
    mute, tache, tests = P.reparation(projet, "comparaison")
    env = Environnement(mute, tache, lanceur_de_tests=tests)
    rec = EnregistreurEssais(env, tache, outils["vocabulaire"], outils["jetons"], TRAITS_CORRIGES)
    try:
        solveur_bruite().solveur_reparation_bruite(rec, tache, forcer=True)
        actions = [p["action"] for p in rec.pas]
        faux = [p["action"] for p in rec.pas if p["essai faux"]]
        k = [i for i, a in enumerate(actions) if a == "lancer_tests"][1]           # le test rouge de l'essai faux
        assert faux and all(a.startswith("<op>") or a.startswith("lire") for a in faux), faux
        assert all(p["essai faux"] == (i < k and p["action"] in faux and i >= actions.index(faux[0])) for i, p in enumerate(rec.pas))
        assert not any(p["essai faux"] for p in rec.pas[k:]) and env.verdict == "fait"
        assert not [p for p in rec.pas if p["exclu"]], [(p["action"], p["exclu"]) for p in rec.pas if p["exclu"]]
    finally:
        env.fermer()


def test_b_l_essai_rate_devient_un_fait_et_n_est_plus_propose(projet, outils):
    from reflexion.environnement import Environnement
    from reflexion.solveurs import Enregistreur, aller_a, faire_toutes
    from pilote.code_essais import (TRAITS_CORRIGES, ConstructeurEssais, EtatGrapheEssais, installer_le_suivi, solveur_bruite)
    from pilote.code_etat import cles_de_l_action, suivre
    SB = solveur_bruite()
    v, j = outils["vocabulaire"], outils["jetons"]
    mute, tache, tests = P.reparation(projet, "constante")
    site, mutation = tache["vérité"]["site"], tache["mutation"]
    env = Environnement(mute, tache, lanceur_de_tests=tests)
    try:
        suivi = installer_le_suivi(env)
        rec = Enregistreur(env, avec_fenetres=False)
        rec.faire("lancer_tests")
        aller_a(rec, site)
        faux = SB.ops_de_correction_essais(env, tache, mutation, site, 1, False)          # `copier $1 #site texte=…` (la fausse valeur)
        faire_toutes(rec, faux)
        sorte, cles_fausses = cles_de_l_action(env, faux[0])
        assert not rec.faire("lancer_tests").startswith("ok") and not suivi.rates
        assert rec.faire("rembobiner").startswith("ok")
        assert len(suivi.rates) == 1 and suivi.rates[0]["cible"] == site and suivi.rates[0]["fait"] is not None, (suivi.rates, getattr(suivi, "derniere_erreur", None))
        valeur_fausse = cles_fausses[-2][1]
        assert suivi.rates[0]["texte"] == f"texte={valeur_fausse}"
        assert env.journal.valeur(suivi.rates[0]["fait"], "valeur_écrite") == f"texte={valeur_fausse}"
        # l'état : une ligne pour le fait, reliée au but et au site par l'arête `essai_raté`
        obs = env.observer()
        etat = EtatGrapheEssais(env, obs, v, j, TRAITS_CORRIGES)
        k = next(k for k in range(len(etat.lignes())) if etat.noeud_de_la_ligne(k) == suivi.rates[0]["fait"])
        assert (k, etat._rang(site), "arête:essai_raté", 0) in etat.aretes()
        assert any(t == k and r == "arête:essai_raté" for _, t, r, _ in etat.aretes())
        # le masque : au même site, la même valeur n'est plus proposée ; sans le trait, elle l'est
        aller_a(rec, site)
        obs = env.observer()
        for traits, attendu in ((TRAITS_CORRIGES, False), (TRAITS_CORRIGES - {"masque_essais_rates"}, True)):
            c = ConstructeurEssais(env, EtatGrapheEssais(env, obs, v, j, traits))
            c.commencer("op:copier")
            for cle in cles_fausses[:-2]:
                d = c.decision()
                c.choisir(next(i for i, x in enumerate(d.candidats) if x.cle == cle))
            d = c.decision()
            assert d.sorte == "valeur" and (("valeur", valeur_fausse) in [x.cle for x in d.candidats]) == attendu
        # l'écriture juste passe le masque
        juste = SB.ops_de_correction_essais(env, tache, mutation, site, 4, True)
        c = ConstructeurEssais(env, EtatGrapheEssais(env, obs, v, j, TRAITS_CORRIGES))
        _, raison = suivre(c, *cles_de_l_action(env, juste[0]))
        assert raison is None, raison
        faire_toutes(rec, juste)
        assert rec.faire("lancer_tests").startswith("ok")
    finally:
        env.fermer()


def test_c_rendre_fait_seulement_apres_un_test_vert(projet, outils):
    from reflexion.environnement import Environnement
    from reflexion.solveurs import Enregistreur, aller_a, faire_toutes
    from pilote.code_essais import TRAITS_CORRIGES, ConstructeurEssais, EtatGrapheEssais, dernier_test_vert, solveur_bruite
    v, j = outils["vocabulaire"], outils["jetons"]
    mute, tache, tests = P.reparation(projet, "comparaison")
    site = tache["vérité"]["site"]
    env = Environnement(mute, tache, lanceur_de_tests=tests)

    def verdicts(traits=TRAITS_CORRIGES):
        c = ConstructeurEssais(env, EtatGrapheEssais(env, env.observer(), v, j, traits))
        c.commencer("rendre")
        return [x.cle[1] for x in c.decision().candidats]
    try:
        rec = Enregistreur(env, avec_fenetres=False)
        rec.faire("lancer_tests")
        assert not dernier_test_vert(env) and "fait" not in verdicts() and "échec" in verdicts()
        assert "fait" in verdicts(TRAITS_CORRIGES - {"rendre_sur_vert"})
        aller_a(rec, site)
        faire_toutes(rec, solveur_bruite().ops_de_correction_essais(env, tache, tache["mutation"], site, 1, True))
        assert "fait" not in verdicts()                                  # écrit mais pas testé
        assert rec.faire("lancer_tests").startswith("ok") and dernier_test_vert(env) and "fait" in verdicts()
    finally:
        env.fermer()


def test_d_la_cible_d_une_note_n_est_pas_un_noeud_neuf(projet, outils):
    from reflexion.environnement import Environnement
    from reflexion.solveurs import Enregistreur, aller_a
    from pilote.code_essais import TRAITS_CORRIGES, ConstructeurEssais, EtatGrapheEssais
    from pilote.code_etat import caches_du_pilote
    v, j = outils["vocabulaire"], outils["jetons"]
    mute, tache, tests = P.reparation(projet, "constante")
    site = tache["vérité"]["site"]
    env = Environnement(mute, tache, lanceur_de_tests=tests)
    try:
        rec = Enregistreur(env, avec_fenetres=False)
        rec.faire("lancer_tests")
        aller_a(rec, site)
        assert rec.faire(f"<op> copier $1 #{site} </op>").startswith("ok")
        neuf = env.noeud_du_repere("$1")
        rec.faire(f"lire #{neuf}")
        c = ConstructeurEssais(env, EtatGrapheEssais(env, env.observer(), v, j, TRAITS_CORRIGES))
        c.commencer("noter")
        c.choisir(0)
        cibles = [x.cle[1] for x in c.decision().candidats if x.cle[0] == "noeud"]
        assert cibles and site in cibles
        seuil = caches_du_pilote(env)["seuil"]
        assert (neuf in cibles) == hasattr(env.m, "version_dead_parts") and neuf >= seuil
        faits = [n for n in cibles if n in env.visibles]                   # une erreur, une note : ids de la version de la TÂCHE, gardés
        assert all(n >= seuil for n in faits)
        assert faits or not [k for k in env.visibles], (cibles, list(env.visibles)[:5])
    finally:
        env.fermer()


def test_a_prime_l_essai_faux_note_sa_valeur(projet, outils):
    """(a') l'essai faux est précédé d'une note `valeur_retenue` qui porte SA valeur (fausse), marquée essai faux comme ses écritures."""
    from reflexion.environnement import Environnement
    from pilote.code_essais import TRAITS_CORRIGES, EnregistreurEssais, solveur_bruite
    SB = solveur_bruite()
    for sorte in ("comparaison", "constante"):
        mute, tache, tests = P.reparation(projet, sorte)
        env = Environnement(mute, tache, lanceur_de_tests=tests)
        rec = EnregistreurEssais(env, tache, outils["vocabulaire"], outils["jetons"], TRAITS_CORRIGES)
        try:
            SB.solveur_reparation_bruite(rec, tache, forcer=True, noter_l_essai_faux=True)
            notes = [p for p in rec.pas if p["action"].startswith("noter valeur_retenue")]
            assert len(notes) == 2 and notes[0]["essai faux"] and not notes[1]["essai faux"], [(p["action"], p["essai faux"]) for p in notes]
            assert notes[0]["action"].split()[-1] != notes[1]["action"].split()[-1]
            k = next(i for i, p in enumerate(rec.pas) if p is notes[0])
            assert rec.pas[k + 1]["action"].startswith("<op>") and env.verdict == "fait"
            assert not [p for p in rec.pas if p["exclu"]], [(p["action"], p["exclu"]) for p in rec.pas if p["exclu"]]
        finally:
            env.fermer()
