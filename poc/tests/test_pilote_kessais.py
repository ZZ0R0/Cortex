"""Les tests du réessai filtré par les tests sur les vrais commits (PLAN-REFLEXION §26, `pilote/code_kessais.py`, `pilote/code_critique.py`).

Ce qu'on vérifie : (1) la borne d'un fichier — une valeur neuve pointable (un mot du message, un identifiant du fichier d'avant, un natif)
le laisse couvert, une chaîne neuve le découvre ; (2) l'essai gardé à K (le premier filtre vert parmi les K premiers, sinon l'essai 0) et
les comptes qui en sortent : arbre identique, coïncidence (filtre vert, arbre faux), plafond d'un filtre parfait ; (3) le critique : ses
traits se calculent sur un essai, son partage par commit ne fuit pas, son classement place l'essai le mieux noté en tête.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def test_borne_d_un_fichier():
    from pilote.code_kessais import borne_d_un_fichier
    avant = "import logging\n\nlevel = logging.DEBUG\n"
    # « INFO » est un mot du message : couvert
    b = borne_d_un_fichier("Set default logging level to INFO", avant, [{"op": "créer", "type": "attribut", "attributs": {"nom": "INFO"}}])
    assert b["couvert"] and b["par origine"] == {"message": 1}
    # `level` est un identifiant du fichier, `len` un natif : couvert
    b = borne_d_un_fichier("Refactor", avant, [{"op": "créer", "type": "nom", "attributs": {"nom": "level"}},
                                                {"op": "créer", "type": "nom", "attributs": {"nom": "len"}}])
    assert b["couvert"] and b["par origine"] == {"fichier": 1, "natif": 1}
    # une chaîne neuve : aucune origine, non couvert, et la valeur manquante est gardée pour la lecture
    b = borne_d_un_fichier("Print errors", avant, [{"op": "créer", "type": "littéral", "attributs": {"texte": "'erreur de lecture'"}}])
    assert not b["couvert"] and b["manquantes"] == [("texte", "littéral", "'erreur de lecture'")]


def _essai(i, vert, identique, compile_=True):
    return {"i": i, "filtre": {"ok": vert, "pytest": True}, "juge": {"ast identique": identique, "trivial": False, "faible": compile_,
                                                                       "compile": compile_},
            "bonne fonction": True, "secondes jeu": 1.0, "secondes filtre": 1.0, "pas": 10}


def test_garde_et_comptes():
    from pilote.code_kessais import garde, resumer_fichiers
    # fichier A : l'essai 2 est vert et juste ; fichier B : l'essai 1 est vert mais faux (coïncidence) ; fichier C : rien de vert,
    # mais l'essai 3 est juste (le filtre ne le voit pas : il compte au plafond d'un filtre parfait, pas au gardé)
    a = {"split": "dev", "avec pytest": True, "filtre aveugle": None, "secondes": 3.0,
         "essais": [_essai(0, False, False), _essai(1, False, False), _essai(2, True, True), _essai(3, False, False)]}
    b = {"split": "dev", "avec pytest": True, "filtre aveugle": None, "secondes": 3.0,
         "essais": [_essai(0, False, False), _essai(1, True, False), _essai(2, False, False), _essai(3, False, False)]}
    c = {"split": "dev", "avec pytest": True, "filtre aveugle": None, "secondes": 3.0,
         "essais": [_essai(0, False, False), _essai(1, False, False), _essai(2, False, False), _essai(3, False, True)]}
    assert [garde(x, 1) for x in (a, b, c)] == [0, 0, 0]
    assert [garde(x, 2) for x in (a, b, c)] == [0, 1, 0]
    assert [garde(x, 4) for x in (a, b, c)] == [2, 1, 0]
    r = resumer_fichiers([a, b, c], k_mesures=(1, 2, 4))["dev"]["par K"]
    assert r[1]["arbre identique"] == 0 and r[1]["filtre vert"] == 0
    assert r[2]["filtre vert"] == 1 and r[2]["coïncidences (filtre vert, arbre différent)"] == 1
    assert r[4]["arbre identique"] == 1 and r[4]["filtre vert"] == 2 and r[4]["coïncidences (filtre vert, arbre différent)"] == 1
    assert r[4]["plafond filtre parfait (un essai identique parmi K)"] == 2
    # essais joués en s'arrêtant au premier vert : A 3, B 2, C 4
    assert r[4]["essais joués (arrêt au premier vert) : total"] == 9


def test_critique_traits_partage_et_ordre():
    import numpy as np
    import pytest
    from pilote.code_critique import N_TRAITS, cote_du_critique, pytest_jusqu_au_vert, traits_d_un_essai, verifier_le_partage
    avant = "setup(name='a', version='1.0.0')\n"
    juste = {"i": 0, "rendu": "setup(name='a', version='1.0.3')\n", "sortes": ["lire", "op:copier", "op:remplacer", "rendre"], "pas": 4,
             "verdict rendu": "fait", "log-probas": [-0.1, -0.2, -0.05]}
    recopie = {**juste, "i": 1, "rendu": avant, "log-probas": [-0.1, -2.0, -0.3]}
    essais = [juste, recopie, {**juste, "i": 2}]
    v = traits_d_un_essai("Change version number to '1.0.3'", avant, juste, essais)
    assert v.shape == (N_TRAITS,) and v.dtype == np.float32
    assert v[0] == 1.0 and v[1] == 1.0          # compile, diffère
    assert v[7] == 1.0                          # le seul jeton neuf ('1.0.3') est un mot du message
    accord_texte = v[N_TRAITS - 4 - 2]
    assert abs(accord_texte - 2 / 3) < 1e-6     # deux essais sur trois rendent ce texte
    sans = traits_d_un_essai(None, None, {"sortes": ["lire"], "pas": 1}, None)
    assert list(sans[-4:]) == [0.0, 0.0, 1.0, 0.0]   # ni rendu ni tirage : drapeaux à zéro ; source inconnue
    # le partage : le test reste test, un commit du dev a toujours le même côté
    assert cote_du_critique("cortex:abc", "test") == "test"
    assert cote_du_critique("cortex:abc", "dev") == cote_du_critique("cortex:abc", "dev") in ("dev", "entraînement")
    with pytest.raises(ValueError):
        verifier_le_partage([{"cle": "c:1", "côté": "dev"}, {"cle": "c:1", "côté": "test"}])
    # l'ordre des pytest : trois propositions, la troisième verte ; le texte en double et celui qui ne compile pas ne coûtent rien
    g = [({"compile": True, "texte": "a", "filtre": False}, 0.1), ({"compile": True, "texte": "a", "filtre": False}, 0.2),
         ({"compile": False, "texte": "b", "filtre": False}, 0.3), ({"compile": True, "texte": "c", "filtre": True}, 0.9)]
    assert pytest_jusqu_au_vert(g, [0, 1, 2, 3]) == (2, True)
    assert pytest_jusqu_au_vert(g, sorted(range(4), key=lambda k: -g[k][1])) == (1, True)
