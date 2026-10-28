"""Les tests du pilote sur le code (PLAN-REFLEXION §11), sur le petit projet des tests de la réflexion (`pkg/a.py` : `double`, `triple`,
`somme` ; `pkg/b.py` : `quadruple(x) = double(double(x))`).

Ce qu'on vérifie : (1) chaque action des solveurs se lit en choix du `Constructeur` et s'y réécrit à l'identique ; (2) toute suite de
choix finit sur une action que le masque de l'environnement accepte (une action mal formée n'est pas exprimable) ; (3) le réseau rend,
décision par décision, les mêmes scores qu'en lot ; (4) un petit réseau entraîné sur la démonstration d'une tâche la résout seul en
boucle fermée, et le juge (contrôle, compilation) la déclare réussie.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

# Les tests tournent sur l'environnement GELÉ (`pilote/code_gel.py`, le commit du jeu v1) : l'environnement vivant (`poc/reflexion/`) est
# refondu par un autre chantier pendant ce travail (le 28 octobre à 06 h 30 : plus de `Monde.figer`, plus de `Environnement.neuf_par_id`).
# Le gel doit passer en tête de `sys.path` avant le premier `import reflexion` ; dans une session pytest qui collecte aussi
# `test_reflexion_*`, cela changerait ce que voient ces tests : la session normale ne lance donc qu'un test, `test_sur_le_gel`, qui
# relance ce fichier dans un sous-processus avec PILOTE_GEL=1.
SUR_LE_GEL = os.environ.get("PILOTE_GEL") in ("1", "vivant")
if os.environ.get("PILOTE_GEL") == "1":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from pilote import code_gel
    code_gel.installer()
    tk = code_gel.takalaya_gele()
elif os.environ.get("PILOTE_GEL") == "vivant":          # l'environnement de l'arbre de travail (jeu v2), son propre module takalaya
    from reflexion.module import charger
    tk = charger()
else:
    tk = None


def test_sur_le_gel():
    if SUR_LE_GEL:
        pytest.skip("déjà dans le sous-processus")
    if str(Path(__file__).resolve().parents[1]) not in sys.path:
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from pilote import code_gel
    if not code_gel.MODULE_V3.exists() and not (code_gel.dossier_du_gel() / "takalaya.so").exists():
        pytest.skip("takalaya V3 absent")
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", __file__, "-k", "not test_sur_le_gel"],
                       cwd=Path(__file__).resolve().parents[1], env={**os.environ, "PILOTE_GEL": "1"}, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout[-4000:] + r.stderr[-2000:]
    assert " passed" in r.stdout and "failed" not in r.stdout, r.stdout[-2000:]


sur_le_gel = pytest.mark.skipif(not SUR_LE_GEL, reason="lancé par test_sur_le_gel, dans un sous-processus")

A = '''\
FACTEUR = 3


def double(x):
    return 2 * x


def triple(y):
    return FACTEUR * y


def somme(x, y):
    total = double(x) + triple(y=y)
    total = total + double(y)
    return total
'''
B = '''\
from pkg.a import double


def quadruple(x):
    return double(double(x))
'''


def monde_neuf(racine):
    """Le monde du petit projet, neuf. (Sur l'arbre de travail du 28 octobre à 06 h, une tâche jouée une seconde fois dans le même monde
    après `recharger` ne rend plus `def double(x, *, strict):` mais `def double(x, strict):` — un défaut de l'environnement vivant, pas
    du gel ; le test de boucle fermée prend donc un monde neuf pour chaque partie.)"""
    from reflexion.monde import monde_du_poc
    for chemin, texte in {"poc/pkg/__init__.py": "", "poc/pkg/a.py": A, "poc/pkg/b.py": B}.items():
        (racine / chemin).parent.mkdir(parents=True, exist_ok=True)
        (racine / chemin).write_text(texte, encoding="utf-8")
    m = monde_du_poc(tk, racine, "essai")
    if hasattr(m, "figer"):                 # l'environnement d'avant D112 rechargeait la base avant chaque tâche
        m.figer(racine / "base.rkyv")
    return m


@pytest.fixture(scope="module")
def monde(tmp_path_factory):
    from reflexion.monde import monde_du_poc
    racine = tmp_path_factory.mktemp("projet")
    for chemin, texte in {"poc/pkg/__init__.py": "", "poc/pkg/a.py": A, "poc/pkg/b.py": B}.items():
        (racine / chemin).parent.mkdir(parents=True, exist_ok=True)
        (racine / chemin).write_text(texte, encoding="utf-8")
    m = monde_du_poc(tk, racine, "essai")
    if hasattr(m, "figer"):                 # l'environnement d'avant D112 rechargeait la base avant chaque tâche
        m.figer(racine / "base.rkyv")
    return m


@pytest.fixture(scope="module")
def outils(monde):
    from reflexion.environnement import Environnement
    from reflexion.taches import Index, taches_parametre, taches_remplacement, taches_renommage
    from pilote.code_etat import Jetons, Vocabulaire, amorcer
    from pilote.jetons import apprendre
    from reflexion.environnement import ROLES
    index = Index(monde)
    taches = {"paramètre": next(t for t in taches_parametre(index) if t["fonction"] == "double" and t["erreur"] is None),
              "renommage": next(t for t in taches_renommage(index) if t["portée"] == "module" and t["erreur"] is None),
              "remplacement": next(t for t in taches_remplacement(index) if t["fonction"] == "double" and t["erreur"] is None)}
    v = Vocabulaire()
    env = Environnement(monde, taches["paramètre"])
    amorcer(v, env)
    env.fermer()
    for cle in ["nom_neuf", "nom_cherché", *ROLES]:
        v.id(f"clé:{cle}")
    for cle, valeur in [("sorte", "bool"), ("sorte", "mot_clé_seul"), ("contexte", "paramètre"), ("contexte", "lecture"),
                        ("résolution", "interne"), ("contexte", "définition"), ("contexte", "importation"), ("nom", "args"),
                        ("nom", "kwargs"), ("sorte", "étoile"), ("sorte", "double_étoile"), ("asynchrone", "False")]:
        v.compter_constante(cle, valeur)
    v.attributs_de_calque = {"fonction": ["asynchrone"]}
    v.geler(1)
    v.gele = False
    jetons = Jetons(apprendre([A, B], None, taille=300))
    return {"index": index, "taches": taches, "vocabulaire": v, "jetons": jetons}


def rejouer(monde, tache, outils):
    """Le solveur de la tâche joué avec l'enregistreur du pilote ; rend (env ouvert, enregistreur)."""
    from reflexion.environnement import Environnement
    from reflexion.solveurs import SOLVEURS
    from pilote.code_demonstrations import EnregistreurDuPilote
    recharger(monde)
    env = Environnement(monde, tache)
    rec = EnregistreurDuPilote(env, tache, outils["vocabulaire"], outils["jetons"])
    SOLVEURS[tache["famille"]](rec, tache)
    return env, rec


def recharger(monde) -> None:
    """La base d'avant toute tâche : rechargée par l'environnement d'avant D112 (`Monde.recharger`) ; depuis, les ids d'une version
    jetée sont rendus et le monde n'a plus rien à recharger."""
    if hasattr(monde, "recharger"):
        monde.recharger(tk)


def sans_nom_neuf(action: str) -> str:
    return re.sub(r"^(<op> (?:créer|créer_calque|renommer) )\$\d+", r"\1$N", action)


@sur_le_gel
@pytest.mark.parametrize("famille", ["paramètre", "renommage", "remplacement"])
def test_les_actions_des_solveurs_se_lisent_en_choix(monde, outils, famille):
    env, rec = rejouer(monde, outils["taches"][famille], outils)
    try:
        assert env.verdict == "fait"
        exclus = [(p["action"], p["exclu"]) for p in rec.pas if p["exclu"]]
        assert not exclus, exclus
        for p in rec.pas:
            assert sans_nom_neuf(p["texte du pilote"]) == sans_nom_neuf(p["action"])
            assert p["sorte"] >= 0
            for _, _, cands, cibles in p["decisions"]:
                assert len(cands) and cibles and all(0 <= c < len(cands) for c in cibles)
    finally:
        env.fermer()


@sur_le_gel
def test_toute_suite_de_choix_est_dans_le_masque(monde, outils):
    """À chaque pas du solveur, pour chaque sorte permise, deux suites de choix (toujours le premier candidat, toujours le dernier)
    finissent sur une action que `solveurs.dans_le_masque` accepte."""
    from reflexion.environnement import Environnement
    from reflexion.solveurs import SOLVEURS, dans_le_masque
    from pilote.code_etat import Constructeur, Etat
    tache = outils["taches"]["paramètre"]
    recharger(monde)
    env = Environnement(monde, tache)
    essais = []

    class Verifie:
        def __init__(self, env):
            self.env = env

        def faire(self, action):
            obs = env.observer()
            etat = Etat(env, obs, outils["vocabulaire"], outils["jetons"])
            c = Constructeur(env, etat)
            for sorte in c.sortes_permises():
                for premier in (True, False):
                    c.commencer(sorte)
                    while (d := c.decision()) is not None:
                        assert d.candidats, (sorte, d.sorte)
                        c.choisir(0 if premier else len(d.candidats) - 1)
                    texte = c.texte()
                    essais.append((texte, dans_le_masque(env, texte, obs["permis"], obs["éléments"])))
            return env.agir(action)
    try:
        SOLVEURS["paramètre"](Verifie(env), tache)
    finally:
        env.fermer()
    hors = [(t, r) for t, (ok, r) in essais if not ok]
    assert len(essais) > 200 and not hors, hors[:5]


def demonstrations_d_une_tache(monde, outils, famille="paramètre"):
    from pilote.code_entrainer import compacter
    env, rec = rejouer(monde, outils["taches"][famille], outils)
    env.fermer()
    return [compacter(p) for p in rec.pas if not p["exclu"]]


@sur_le_gel
def test_le_reseau_rend_en_boucle_les_scores_du_lot(monde, outils):
    import torch
    from pilote.code_entrainer import assembler
    from pilote.code_modele import PiloteCode
    pas = demonstrations_d_une_tache(monde, outils)
    torch.manual_seed(0)
    r = PiloteCode(len(outils["vocabulaire"].symboles), outils["jetons"].tok.get_vocab_size(), d=32, couches=2, couches_decodeur=1, tetes=2)
    r.eval()
    p = max(pas, key=lambda x: len(x["decisions"]))           # l'appel neuf : une dizaine de décisions
    lot = assembler([p], "cpu")
    with torch.no_grad():
        scores, _ = r.scores_du_lot(lot)
        H, _ = r.preparer(torch.as_tensor(p["lignes"]).long(), torch.zeros((0, p["lignes"].shape[1]), dtype=torch.long))
        Hh = r.hors(r.lignes(torch.as_tensor(p["hors"]).long())) if p["hors"].shape[0] else H.new_zeros((0, r.d))
        sortes, contextes, precedents = [], [], []
        debut = 0
        for j, (sorte, contexte, cands, cibles) in enumerate(p["decisions"]):
            sortes.append(sorte)
            contextes.append(contexte)
            s, V = r.scorer(H, Hh, sortes, contextes, precedents, torch.as_tensor(cands).long())
            assert torch.allclose(s, scores[debut:debut + len(cands)], atol=1e-4), j
            precedents.append(V[cibles[0]])
            debut += len(cands)


@sur_le_gel
def test_l_inference_rapide_rend_les_scores_du_modele(monde, outils):
    """`code_rapide` (décodeur à clés gardées, plongements des lignes gardés, décisions forcées entrées avec la suivante) rend, décision
    par décision, les scores que `PiloteCode` rend en lot, à 1e-4 ; et les mêmes deux fois de suite (le cache des lignes ne change rien)."""
    import numpy as np
    import torch
    from pilote.code_entrainer import assembler
    from pilote.code_modele import PiloteCode
    from pilote.code_rapide import Rapide
    pas = demonstrations_d_une_tache(monde, outils)
    torch.manual_seed(0)
    r = PiloteCode(len(outils["vocabulaire"].symboles), outils["jetons"].tok.get_vocab_size(), d=32, couches=2, couches_decodeur=2, tetes=2)
    r.eval()
    rapide = Rapide(r)
    for p in sorted(pas, key=lambda x: -len(x["decisions"]))[:6]:
        lot = assembler([p], "cpu")
        with torch.no_grad():
            scores, _ = r.scores_du_lot(lot)
        for _ in range(2):
            etape = rapide.pas(np.asarray(p["lignes"], dtype=np.int64))
            etape.hors(np.asarray(p["hors"], dtype=np.int64))
            debut, precedent = 0, None
            for j, (sorte, contexte, cands, cibles) in enumerate(p["decisions"]):
                etape.ajouter(sorte, contexte, precedent)
                if len(cands) == 1 and j > 0:
                    V = etape.vecteurs(np.asarray(cands, dtype=np.int64))
                else:
                    s, V = etape.scorer(np.asarray(cands, dtype=np.int64))
                    assert torch.allclose(s, scores[debut:debut + len(cands)], atol=1e-4), j
                precedent = V[cibles[0]]
                debut += len(cands)


def test_les_premiers_jetons_d_un_texte_long():
    """`Jetons.premiers` (un préfixe découpé, ses deux derniers pré-jetons écartés) rend les n premiers jetons du texte entier."""
    from pilote.code_etat import Jetons
    from pilote.jetons import apprendre
    textes = ["échec : contrôle : échec — 3 sur 4 : #325666 l. 366, #326300 l. 449 ; compilation : ok — 2 fichiers ; pytest : "
              + "réussi 29, sauté 11 " * 40, "def f(x):\n    return x  " * 60, "a" * 900 + " b c", "x   y " * 300, "(" * 500]
    tok = apprendre(textes, None, taille=300)
    j = Jetons(tok)
    for t in textes:
        for n in (1, 6, 16):
            assert j.premiers(t, n) == tok.encode(t).ids[:n], (t[:40], n)


@sur_le_gel
def test_un_reseau_entraine_sur_une_tache_la_resout_seul(outils, tmp_path):
    import torch
    from reflexion.environnement import Environnement
    from pilote.code_boucle import Pilote, episode
    from pilote.code_entrainer import assembler
    from pilote.code_modele import PiloteCode
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    pas = demonstrations_d_une_tache(monde_neuf(tmp_path / "a"), outils)
    monde = monde_neuf(tmp_path / "b")
    torch.manual_seed(0)
    r = PiloteCode(len(outils["vocabulaire"].symboles), outils["jetons"].tok.get_vocab_size(), d=48, couches=2, couches_decodeur=1, tetes=4)
    opt = torch.optim.AdamW(r.parameters(), lr=3e-3)
    lot = assembler(pas, "cpu")
    for _ in range(300):
        perte, bilan = r.perte(lot)
        opt.zero_grad()
        perte.backward()
        opt.step()
        if bilan["actions justes"] == bilan["actions"] and float(perte) < 0.01:
            break
    assert bilan["actions justes"] == bilan["actions"], bilan
    r.eval()
    tache = outils["taches"]["paramètre"]
    recharger(monde)
    env = Environnement(monde, tache)
    try:
        b = episode(env, Pilote(r, outils["vocabulaire"], outils["jetons"]), pas_max=200)
        texte = env.m.render_source(monde.fichiers["poc/pkg/b.py"], env.v_code)
    finally:
        env.fermer()
    assert b["réussie"] and b["verdict rendu"] == "fait" and b["hors du masque"] == 0, (b["juge"], [(p["action"], p["retour"][:60]) for p in b["trajectoire"]])
    assert "return double(double(x, strict=False), strict=False)" in texte


@sur_le_gel
def test_le_correcteur_reprend_un_etat_d_erreur(outils, tmp_path):
    """Le correcteur (`code_correcteur.py`) repris depuis un état d'erreur : la trajectoire du solveur sur la variante à faute de frappe
    (`stirct`) est rejouée jusqu'au `lancer_tests` en échec de la sous-tâche ; le correcteur rembobine, refait l'appel juste, relance les
    tests, garde, rend « fait » ; chaque pas de la correction se lit dans la grammaire du pilote (aucun exclu)."""
    from reflexion.environnement import Environnement
    from reflexion.solveurs import Enregistreur, SOLVEURS
    from reflexion.taches import Index, taches_parametre
    from pilote.code_correcteur import Correcteur
    from pilote.code_demonstrations import EnregistreurDuPilote
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    monde = monde_neuf(tmp_path / "a")
    base = next(t for t in taches_parametre(Index(monde)) if t["fonction"] == "double" and t["erreur"] is None)
    tache = {**base, "id": base["id"] + ":faute", "erreur": "faute_de_frappe", "erreur_site": int(sorted(base["contrôle"]["sites"])[0])}
    env = Environnement(monde, tache)
    rec = Enregistreur(env, avec_fenetres=False)
    SOLVEURS["paramètre"](rec, tache)
    actions = [(p["action"], p["retour"]) for p in rec.pas]
    env.fermer()
    k = next(i for i, (a, r) in enumerate(actions) if a == "lancer_tests" and not r.startswith("ok"))
    monde = monde_neuf(tmp_path / "b")
    env = Environnement(monde, tache)
    try:
        for a, r in actions[:k + 1]:
            assert env.agir(a) == r
        profondeur = env.cadre.profondeur
        assert profondeur == 1
        enregistreur = EnregistreurDuPilote(env, tache, outils["vocabulaire"], outils["jetons"])
        issue = Correcteur(enregistreur, tache).corriger(actions[k][1])
        faites = [p["action"] for p in enregistreur.pas]
        assert issue == "corrigée", (issue, faites)
        assert faites[0] == "rembobiner" and faites[-3:] == ["lancer_tests", "essayer", "rendre fait"], faites
        assert env.cadre.profondeur == 0
        assert not [p["exclu"] for p in enregistreur.pas if p["exclu"]]
    finally:
        env.fermer()
