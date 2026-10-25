"""Vérifie la bascule du POC sur takalaya : le `Graphe` servi par une base, et les quatre démonstrations de `penser.py` dessus."""
from __future__ import annotations

import takalaya

from cortex import marche
from cortex.analyse import analyser
from cortex.graph_takalaya import GrapheTakalaya
from ingestion.vers_takalaya import FAMILLES, Ingestion


def base_test(tmp_path):
    t = takalaya.Takalaya("en", **FAMILLES)
    ing = Ingestion(t)
    textes = ["Water is made of hydrogen and oxygen."] * 4 + ["Fish live in water."] * 3 + ["Water boils at high temperature."] * 2 \
        + ["The guitar has six strings."] * 5 + ["Strings make sound."] * 3
    for n, mots in enumerate(analyser(textes)):
        ing.document(mots, f"doc{n}")
    t.sleep()
    chemin = tmp_path / "base.rkyv"
    t.save(str(chemin))
    return chemin


def test_lecture_marche_et_modification(tmp_path):
    chemin = base_test(tmp_path)
    g = GrapheTakalaya.lire_dossier(chemin)
    # démonstration 1 : lisible
    lecture = g.lire("water", 10)
    assert lecture and all(isinstance(c, str) and p > 0 for c, p in lecture)
    # démonstration 3 et 4 : la marche et les profils tournent, le chemin est un objet
    depart = marche.entree(g, "what is water made of")
    assert g.vocab.forme(depart[0]) == "water"
    chemin_assoc = marche.marcher_association(g, depart, marche.PROFILS["association"])
    assert len(chemin_assoc.pas) >= 2
    rendu = marche.rendre(g, chemin_assoc)
    assert rendu.startswith("water")
    for curseurs in marche.PROFILS.values():
        assert marche.diffuser(g, depart, curseurs) is not None
    # démonstration 2 : on modifie un lien, la marche change
    premier = g.vocab.forme(chemin_assoc.pas[1].notion)
    assert g.modifier("water", premier, 0)
    assert g.base.weight_all(g.vocab.id("water"), g.vocab.id(premier)) == 0
    apres = marche.marcher_association(g, depart, marche.PROFILS["association"])
    assert apres.notions() != chemin_assoc.notions()
    assert not g.modifier("water", "nexistepas", 0)
    g.ecrire(tmp_path / "copie.rkyv")
    assert (tmp_path / "copie.rkyv").exists()
