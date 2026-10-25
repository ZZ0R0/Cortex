"""Vérifie `mesures/couverture.py` sur une base minuscule construite à la main."""
from __future__ import annotations

import takalaya

from ingestion.vers_takalaya import FAMILLES, Ingestion
from cortex.analyse import analyser
from mesures.couverture import Chemins, Resolveur, mesurer


def base_test():
    t = takalaya.Takalaya("en", **FAMILLES)
    ing = Ingestion(t, {"polish-russian war"})
    docs = list(analyser([
        "Polish-Russian War is a Polish film directed by Xawery Żuławski.",
        "Xawery Żuławski is the son of actress Małgorzata Braunek.",
    ]))
    for n, d in enumerate(docs):
        ing.document(d, f"doc{n}")
    return t


def test_resolution_et_chemins():
    t = base_test()
    r = Resolveur(t, souple=True)
    ids, cause = r.resoudre("Xawery Żuławski")
    assert ids and cause == "" and t.name(ids[0]) == "xawery żuławski"         # la suite de noms propres, une notion depuis entites.py
    assert r.resoudre("28 August 1921") == ([], "valeur numérique")
    assert r.resoudre("Quetzalcoatlus Northropi") == ([], "entité absente")
    ch = Chemins(t, largeur=50)
    zul = ids
    braunek, _ = r.resoudre("Małgorzata Braunek")
    assert 0 < ch.relies(zul, braunek, 3) <= 3                                   # żuławski … braunek par « son » ou l'événement
    assert ch.relies(zul, braunek, 0) == -1


def test_mesure_sur_deux_questions():
    t = base_test()
    questions = [
        {"question": "q1", "answer": "Małgorzata Braunek", "context": [["Xawery Żuławski", ["Xawery Żuławski is the son of actress Małgorzata Braunek."]]],
         "evidences": [["Polish-Russian War", "director", "Xawery Żuławski"], ["Xawery Żuławski", "mother", "Małgorzata Braunek"]]},
        {"question": "q2", "answer": "1904", "context": [],
         "evidences": [["Charles Saunders (director)", "date of birth", "8 April 1904"], ["Nobody Here", "spouse", "Someone Else"]]},
    ]
    rapport = mesurer(t, questions, sauts=3, largeur=50, souple=True)
    assert rapport["triplets"] == 4
    assert rapport["couverture_triplets"] == 0.5                                 # les deux de q1
    assert rapport["causes"] == {"valeur numérique": 1, "entité absente": 1}
    assert rapport["couverture_questions"] == 0.5
    assert rapport["couverture_ancres"] == 1.0                                   # q1 : la réponse à portée ; q2 : non mesurable (date)
    assert rapport["par_relation"]["director"] == {"total": 1, "couverts": 1}
    assert any(m["relation"] == "date of birth" and m["cause"] == "valeur numérique" for m in rapport["manques_frequents"])


def test_alias_a_zero_saut():
    """Quatrième campagne (26 octobre 2026) : « Irish » se résout en `irish` et en sa canonique `ireland` (`alias` à rebours) ; `alias` et `dans`
    ne comptent pas de saut dans `Chemins` ; `--sans-alias` (alias=False) mesure comme avant."""
    t = takalaya.Takalaya("en", **FAMILLES)
    ing = Ingestion(t)
    for mots, titre in zip(analyser(["Bono is an Irish singer. He was born in Dublin, Ireland.",
                                     "Richard of Shrewsbury was the son of King Edward IV of England and Elizabeth Woodville."]),
                           ["Bono", "Richard of Shrewsbury, Duke of York"]):
        ing.document(mots, titre)
    r, ch = Resolveur(t), Chemins(t, 50)
    irish, _ = r.resoudre("Irish")
    assert irish[0] == t.id("irish") and t.id("ireland") in irish            # la notion directe d'abord, puis la canonique
    bono = [t.id("bono")]
    assert ch.relies(bono, irish, 2) == 1 and Chemins(t, 50, alias=False).relies(bono, [t.id("irish")], 2) == 2
    assert ch.relies(bono, [t.id("ireland")], 2) == 1                        # « dublin ireland →dans→ ireland » : par le lieu de naissance aussi
    edward, _ = r.resoudre("Edward IV of England")
    assert t.id("king edward iv of england") in edward                       # la graphie canonique du père, par `alias` à rebours
    richard = [t.id("richard of shrewsbury duke of york")]
    assert ch.relies(richard, [t.id("edward iv of england")], 2) == 2         # enfant → événement parent → canonique (= alias, zéro saut)
    assert Chemins(t, 50, alias=False).relies(richard, [t.id("edward iv of england")], 2) == -1
    rapport = mesurer(t, [{"question": "Who is the father of Richard of Shrewsbury?", "answer": "Edward IV of England", "type": "compositional",
                           "evidences": [["Richard of Shrewsbury, Duke of York", "father", "Edward IV of England"], ["Bono", "country of citizenship", "Irish"]]}], 2, 50)
    assert rapport["triplets_couverts"] == 2 and rapport["alias_gratuits"]
    # sans les alias gratuits, le père n'est plus atteint (trois sauts) ; « Irish » l'est encore, à deux sauts (ireland →alias→ irish)
    assert mesurer(t, [{"question": "", "answer": "", "evidences": [["Richard of Shrewsbury, Duke of York", "father", "Edward IV of England"]]}], 2, 50, alias=False)["triplets_couverts"] == 0
