"""Test de C6 (PLAN-RAISONNEMENT §2.2, `code_sachable/boucle.py`) : la boucle d'auto-amélioration.

Ce qui est vérifié, sur des cas réels de MBPP :
1. la recherche « tous les verts » au réglage `verts_max = 1` rend le même programme, au même rang d'essai, que la recherche de C4 suite
   (`recherche.RechercheReseau`) — la mesure de la boucle est comparable aux 35 justes de C4c ;
2. un programme trouvé se rejoue choix par choix en démonstration (au format de `demonstrations.py`) et redonne le même texte ;
3. le passage qui calcule aussi l'état lu par la tête de valeur rend les mêmes logits que `Marcheur.forward` ;
4. aucune démonstration de MBPP test ou validation n'entre dans l'entraînement (la garde lève) ;
5. l'aire sous la courbe ROC de la tête de valeur se calcule juste sur un cas fait à la main.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

DONNEES = Path(__file__).resolve().parent.parent / "data"
TACHES = DONNEES / "connaissance" / "c2c3" / "taches-mbpp-full.jsonl"
MODELE = DONNEES / "modeles" / "marcheur-code-c4b-enonce-anonyme.pt"


def test_raisonnement_boucle_aire_roc_et_garde_contre_la_fuite(tmp_path):
    from code_sachable.boucle import aire_roc, verifier_sans_fuite
    # deux positifs (0,9 et 0,4), deux négatifs (0,5 et 0,1) : 3 paires bien rangées sur 4
    assert aire_roc([0.9, 0.4, 0.5, 0.1], [True, True, False, False]) == pytest.approx(0.75)
    assert aire_roc([0.3, 0.3], [True, False]) == pytest.approx(0.5)
    bon = tmp_path / "bon.jsonl"
    bon.write_text(json.dumps({"id": "mbpp/601", "jeu": "mbpp-full", "cote": "train"}) + "\n", encoding="utf-8")
    assert verifier_sans_fuite([str(bon)]) == 1
    for cote in ("test", "validation"):
        mauvais = tmp_path / f"{cote}.jsonl"
        mauvais.write_text(json.dumps({"id": "mbpp/12", "jeu": "mbpp-full", "cote": cote}) + "\n", encoding="utf-8")
        with pytest.raises(ValueError):
            verifier_sans_fuite([str(mauvais)])


@pytest.mark.skipif(not (TACHES.exists() and MODELE.exists()), reason="tâches de MBPP ou marcheur de C4 suite absents")
def test_raisonnement_boucle_recherche_rejeu_et_passage():
    import torch
    from code_sachable.bac import Bac
    from code_sachable.boucle import BORNES_C3, MODELE_DE_BASE, RechercheBoucle, passage, rejouer, taches_mbpp
    from code_sachable.enonce import environnement_enonce, tuteurs_enonce
    from code_sachable.entrainer import charger
    from code_sachable.marcheur import Politique, Specification, assembler, encoder_pas
    from code_sachable.recherche import RechercheReseau
    torch.set_num_threads(2)
    dev = torch.device("cpu")
    pol = Politique(charger(MODELE_DE_BASE, dev), dev)
    T = tuteurs_enonce()
    env = environnement_enonce(T, **BORNES_C3)
    # MBPP 141 (« sort a list of elements using pancake sort ») : C4 suite trouve `return sorted(nums)` au 2ᵉ programme ;
    # MBPP 127 (« multiply two integers ») : `v1 = y * x` / `return v1` au 16ᵉ
    taches = {t["id"]: t for t in taches_mbpp("mbpp-full", "test") if t["id"] in ("mbpp/141", "mbpp/127")}
    with Bac(delai=0.5) as bac:
        for i, attendu in (("mbpp/141", 2), ("mbpp/127", 16)):
            t = taches[i]
            ancien = RechercheReseau(env, pol, 1.0, 1000, 90.0).resoudre(t, bac, t["tests"])
            neuf = RechercheBoucle(env, pol, 1.0, 1000, 90.0, verts_max=1).resoudre(t, bac, t["tests"])
            assert ancien["programme"] == neuf["programme"] and ancien["essayes"] == neuf["essayes"] == attendu
            # plusieurs verts : le premier est le même ; chacun se rejoue en démonstration qui redonne son texte
            plusieurs = RechercheBoucle(env, pol, 1.0, 200, 90.0, verts_max=3, rouges_gardes=5).resoudre(t, bac, t["tests"])
            assert plusieurs["verts"][0]["programme"] == neuf["programme"] and len(plusieurs["verts"]) >= 2
            assert plusieurs["rouges"]
            for v in plusieurs["verts"] + plusieurs["rouges"]:
                pas = rejouer(env, t, v["choix"])
                assert pas is not None and len(pas) == len(v["choix"])
                assert all(0 <= p["cible"] < len(p["options"]) for p in pas)
                e = env.commencer(t)
                for p in pas:
                    e = env.suivant(e, p["cible"])
                assert env.programme(e) == v["programme"]
        # le passage avec l'état : mêmes logits que le réseau
        t = taches["mbpp/141"]
        spec = Specification(t)
        e = env.commencer(t)
        cfg = pol.reseau.config
        p = encoder_pas(spec, e.pile[0].sorte, e.pile[0].place, env.rendre_partiel(e, marques=True),
                        [[v, lp] for v, lp, _ in e.options[:64]], cfg["deja_ecrit"], cfg["anonyme"])
        lot = assembler([p, p], dev)
        with torch.no_grad():
            a = pol.reseau(lot)
            b, etat = passage(pol.reseau, lot)
        assert torch.allclose(a, b) and etat.shape == (2, 2 * cfg["d"])


def test_raisonnement_boucle_variante_sans_son_origine_et_morceaux():
    """Une variante de la fabrique (MBPP 602 v0) est cherchée sous l'identifiant de son origine, retirée des comptes du tuteur ; une
    tâche de MBPP train est retirée d'elle-même ; une fonction du corpus ne retire rien. `part` k/n découpe sans recouvrement."""
    from code_sachable.boucle import charger_taches, tache_de_recherche
    v = {"id": "i4/mbpp-variante/602/v0", "jeu": "i4-mbpp-variante", "cote": "train", "origine": "mbpp/602"}
    tr, exclue = tache_de_recherche(v)
    assert tr["id"] == "mbpp/602" and exclue == "mbpp/602" and v["id"] == "i4/mbpp-variante/602/v0"
    assert tache_de_recherche({"id": "mbpp/605", "jeu": "mbpp-full", "cote": "train"})[1] == "mbpp/605"
    assert tache_de_recherche({"id": "i4/corpus/x", "jeu": "i4-corpus", "cote": "train"})[1] is None
    if TACHES.exists():
        a = [t["id"] for t in charger_taches({"cotes": ["validation"], "jeu": "mbpp-full", "part": "0/2"})]
        b = [t["id"] for t in charger_taches({"cotes": ["validation"], "jeu": "mbpp-full", "part": "1/2"})]
        assert a and b and not set(a) & set(b) and len(a) + len(b) == 90
