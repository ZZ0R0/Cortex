"""Les tests des deux trous de l'inférence du pilote sur le code, bouchés à l'exécution par `pilote/code_correcteur.py`
(`appliquer_correctifs` ; rapport du 1ᵉʳ novembre 2026 : la cause de la dégradation de l'imitation corrective sur v1).

Ce qu'on vérifie, sur le petit projet des tests du pilote (`pkg/a.py`, `pkg/b.py`, fixtures de `test_pilote_code.py`) :
(1) « masque » : dans l'appel neuf de la tâche paramètre (`double(…, strict=False)`), une fois le mot-clé neuf placé en `mot_clé#1`, il
n'est plus une cible d'un `mot_clé#2` — reporté dans `code_etat._cibles_du_role` le 1ᵉʳ novembre (P1) : vrai avec et sans le correctif à
l'exécution ; et chaque action du solveur se lit toujours en choix (le correctif n'ôte aucune cible de démonstration) ;
(2) « precedent » : à une décision dont deux candidats portent la même clé (la valeur `interne` de `résolution` : le symbole connu et
l'attribut lu sur l'appel visible), `scorer` rend les mêmes scores, et le vecteur de chaque candidat devient celui du premier de même clé
— celui qui entre dans la décision suivante à l'imitation (`cibles[0]`) ;
(3) le tirage du renforcement rend le premier candidat de même clé.
Comme `test_pilote_code.py`, ces tests tournent sur l'environnement gelé, dans un sous-processus (`PILOTE_GEL=1`).
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

SUR_LE_GEL = os.environ.get("PILOTE_GEL") == "1"
if SUR_LE_GEL:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from test_pilote_code import monde, outils, recharger  # noqa: F401 — les fixtures et le gel (installé à l'import)


def test_sur_le_gel_correctifs():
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


sur_le_gel = pytest.mark.skipif(not SUR_LE_GEL, reason="lancé par test_sur_le_gel_correctifs, dans un sous-processus")


def etats_de_l_appel_neuf(monde, outils):
    """Le solveur de la tâche paramètre rejoué jusqu'à son premier `<op> créer … appel` ; rend (env ouvert, état, constructeur,
    sorte, clés de l'action)."""
    from reflexion.environnement import Environnement
    from reflexion.solveurs import SOLVEURS
    from pilote.code_etat import Constructeur, Etat, cles_de_l_action

    class Arret(Exception):
        pass
    tache = outils["taches"]["paramètre"]
    recharger(monde)
    env = Environnement(monde, tache)
    vu = {}

    class Rejoue:
        def __init__(self, env):
            self.env = env

        def faire(self, action):
            if action.startswith("<op> créer") and " appel " in action and "mot_clé#1:" in action:
                obs = env.observer()
                etat = Etat(env, obs, outils["vocabulaire"], outils["jetons"])
                sorte, cles = cles_de_l_action(env, action)
                vu.update(etat=etat, constructeur=Constructeur(env, etat), sorte=sorte, cles=cles, action=action)
                raise Arret
            return env.agir(action)
    try:
        SOLVEURS["paramètre"](Rejoue(env), tache)
    except Arret:
        pass
    assert vu, "pas d'appel neuf à mot-clé dans la démonstration"
    return env, vu


def jusqu_au_mot_cle(c, sorte, cles):
    """Suit les clés du solveur jusqu'au nœud de `mot_clé#1` compris ; rend ce nœud."""
    c.commencer(sorte)
    k = 0
    while (d := c.decision()) is not None:
        cle = cles[k]
        i = next(i for i, x in enumerate(d.candidats) if x.cle == cle)
        c.choisir(i)
        k += 1
        if d.contexte == "rôle:mot_clé":
            return cle[1]
    raise AssertionError("pas de mot-clé dans l'action")


def cibles_d_un_second_mot_cle(c) -> list:
    d = c.decision()
    i = next((i for i, x in enumerate(d.candidats) if x.cle == ("rôle", "mot_clé")), None)
    if i is None:
        return []
    c.choisir(i)
    return [x.cle[1] for x in c.decision().candidats]


@sur_le_gel
def test_le_masque_ne_place_pas_deux_fois_le_meme_noeud(monde, outils):
    from pilote.code_correcteur import appliquer_correctifs, retirer_correctifs
    from pilote.code_etat import Constructeur, suivre
    env, vu = etats_de_l_appel_neuf(monde, outils)
    try:
        retirer_correctifs()
        c = Constructeur(env, vu["etat"])
        neuf = jusqu_au_mot_cle(c, vu["sorte"], vu["cles"])
        # le correctif « masque » est reporté dans `code_etat.Constructeur._cibles_du_role` (1ᵉʳ novembre, P1) : le trou est bouché même
        # sans `appliquer_correctifs` ; le correctif à l'exécution reste équivalent
        assert neuf not in cibles_d_un_second_mot_cle(c), "le trou : le même mot-clé est une cible de mot_clé#2"
        appliquer_correctifs("masque")
        c = Constructeur(env, vu["etat"])
        neuf = jusqu_au_mot_cle(c, vu["sorte"], vu["cles"])
        assert neuf not in cibles_d_un_second_mot_cle(c)
        # l'action du solveur se lit toujours entière (aucune cible de démonstration ôtée)
        decisions, raison = suivre(Constructeur(env, vu["etat"]), vu["sorte"], vu["cles"])
        assert raison is None, raison
    finally:
        retirer_correctifs()
        env.fermer()


@sur_le_gel
def test_le_vecteur_precedent_est_celui_de_la_premiere_cible(monde, outils):
    import numpy as np
    import torch
    from pilote import code_correcteur
    from pilote.code_correcteur import appliquer_correctifs, premiers_de_meme_cle, retirer_correctifs
    from pilote.code_etat import Constructeur, K
    from pilote.code_modele import PiloteCode
    from pilote.code_rapide import RapideNumpy
    env, vu = etats_de_l_appel_neuf(monde, outils)
    v = outils["vocabulaire"]
    torch.manual_seed(0)
    r = PiloteCode(len(v.symboles) + 1000, outils["jetons"].tok.get_vocab_size(), d=32, couches=2, couches_decodeur=1, tetes=2)
    r.eval()
    rapide = RapideNumpy(r)
    try:
        sorties = {}
        for avec in (False, True):
            retirer_correctifs()
            if avec:
                appliquer_correctifs("precedent")
            c = Constructeur(env, vu["etat"])
            c.commencer(vu["sorte"])
            pas = rapide.pas(np.array(vu["etat"].lignes(), dtype=np.int32))
            k, precedent, double = 0, None, None
            while (d := c.decision()) is not None:
                rangees = np.array([(x.element, v.id(x.symbole), x.rang, -1) for x in d.candidats], dtype=np.int64)
                pas.hors(None)
                pas.ajouter(K[d.sorte], v.id(d.contexte), precedent)
                s, V = pas.scorer(rangees) if len(rangees) > 1 else (None, pas.vecteurs(rangees))
                i = next(i for i, x in enumerate(d.candidats) if x.cle == vu["cles"][k])
                if premiers_de_meme_cle(d) is not None and double is None:
                    double = (np.array(s), np.array(V), premiers_de_meme_cle(d))
                precedent = V[i]
                c.choisir(i)
                k += 1
            sorties[avec] = double
        assert sorties[False] is not None, "aucune décision à deux candidats de même clé dans l'appel neuf"
        (s0, V0, idx), (s1, V1, _) = sorties[False], sorties[True]
        assert np.allclose(s0, s1)                                   # mêmes scores : même choix
        autres = [j for j, p in enumerate(idx) if p != j]
        assert autres and all(np.allclose(V1[j], V0[idx[j]]) for j in range(len(idx)))
        assert any(not np.allclose(V0[j], V0[idx[j]]) for j in autres)   # sans le correctif, un autre vecteur
    finally:
        retirer_correctifs()
        env.fermer()


@sur_le_gel
def test_le_tirage_rend_le_premier_de_meme_cle():
    from pilote import code_correcteur
    from pilote.code_correcteur import appliquer_correctifs, canonique, retirer_correctifs
    from pilote.code_etat import Candidat, Decision
    from pilote.code_renforcer import tireur
    d = Decision("valeur", [Candidat(("valeur", "x"), symbole="val:a=x"), Candidat(("valeur", "y")), Candidat(("valeur", "x"), element=3)])
    try:
        retirer_correctifs()
        code_correcteur._DECISION[0] = d
        assert canonique(2) == 2
        appliquer_correctifs("precedent")
        code_correcteur._DECISION[0] = d
        assert [canonique(i) for i in range(3)] == [0, 1, 0]
        choisir = tireur(7, 1.0)
        assert choisir([-50.0, -50.0, 50.0]) == 0           # le troisième tiré, rendu comme le premier de sa clé
    finally:
        retirer_correctifs()


def test_les_cibles_tirees_suivent_les_decisions():
    """`code_renforcer.cibles_des_pas` : les cibles gardées par `choisir` (la sorte, puis chaque décision à plusieurs candidats) se
    rangent sous les décisions des pas ; une décision forcée a pour cible son seul candidat ; un désaccord rend rien ; `en_exemple` en
    fait les cibles de la perte (la première est le candidat dont le vecteur est entré dans la décision suivante)."""
    import numpy as np
    from pilote.code_renforcer import cibles_des_pas, en_exemple
    c = lambda n: np.zeros((n, 4), dtype=np.int32)  # noqa: E731
    lignes = np.zeros((2, 40), dtype=np.int32)
    pas = [(lignes, [(0, 0, c(3), 1), (5, 0, c(4), 0), (6, 0, c(1), 0), (7, 0, c(2), 1)], []),
           (lignes, [(0, 0, c(1), 0)], [])]
    tirees = [[1], [0, 3], [1], [0]]
    cibles = cibles_des_pas(pas, tirees)
    assert cibles == [[[1], [0, 3], [0], [1]], [[0]]]
    assert cibles_des_pas(pas, [[1], [2], [1], [0]]) is None           # le choix gardé n'est pas la première cible
    assert cibles_des_pas(pas, tirees[:3]) is None                      # un appel de moins
    e = en_exemple((*pas[0], cibles[0]), 0.5)
    assert [d[3] for d in e["decisions"]] == [[1], [0, 3], [0], [1]] and e["poids"] == 0.5
    assert [d[3] for d in en_exemple(pas[0], 1.0)["decisions"]] == [[1], [0], [0], [1]]
