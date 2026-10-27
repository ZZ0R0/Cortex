"""Vérifie le juge commun des mesures d'interaction (mesures/interaction_mesurer.py) : exact, refus, comparaison jugée sur sa décision, les
faits lus d'une conversation, et les comptes du résumé (refus justifiés par la trajectoire de référence)."""
from __future__ import annotations

from base_interaction import base_et_executeur

from intellect.requetes import Session
from mesures.interaction_mesurer import faits_lus, juger, resumer_lignes


def test_juger():
    assert juger("Who is the mother of the director of film X?", "compositional", "Małgorzata Braunek",
                 "The director of X is Xawery Żuławski, whose mother is Małgorzata Braunek.") == {"exact": True, "refus": False}
    assert juger("Q?", "compositional", "Małgorzata Braunek", "The director of X is Xawery Żuławski, but I don't know who Xawery "
                 "Żuławski's mother is.") == {"exact": False, "refus": True}
    # une comparaison : seule la décision compte, pas le nom de l'autre entité écrit après les deux-points
    phrase = "The Mask of Fu Manchu came out first: Blind Shaft was released in 2003 and The Mask of Fu Manchu was released in 1932."
    assert juger("Which film came out first, Blind Shaft or The Mask Of Fu Manchu?", "comparison", "The Mask Of Fu Manchu", phrase)["exact"]
    assert not juger("Which film came out first, Blind Shaft or The Mask Of Fu Manchu?", "comparison", "Blind Shaft", phrase)["exact"]
    assert juger("Are A and B from the same country?", "comparison", "no", "No: A is from China and B is from France.")["exact"]
    assert juger("When did X die?", "compositional", "12 June 1516", "X's father died on 12 June 1516.")["exact"]
    assert not juger("When did X die?", "compositional", "12 June 1516", "X's father died in 1517.")["exact"]


def test_faits_lus_et_resume():
    _, ex = base_et_executeur()
    s = Session()
    r1 = ex.executer('resolve("Blind Shaft")', s)
    r2 = ex.executer(f'follow({r1.valeurs[0].repere}, "publication date")', s)
    assert faits_lus([r1, r2]) == [("Blind Shaft", "publication date", "2003")]
    oracle = {"a": {"issue": "juste"}, "b": {"issue": "manque"}, "c": {"issue": "juste"}}
    lignes = [{"question": "a", "type": "t", "exact": True, "refus": False}, {"question": "b", "type": "t", "exact": False, "refus": True},
              {"question": "c", "type": "t", "exact": False, "refus": True}]
    r = resumer_lignes(lignes, oracle)
    assert (r["exact"], r["base_a_le_chemin"], r["exact_sur_chemin"], r["refus_justifies"], r["refus_injustifies"]) == (1, 2, 1, 1, 1)
    assert r["precision_quand_il_repond_%"] == 100.0
