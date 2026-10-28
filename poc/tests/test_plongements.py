"""Vérifie les plongements calculés depuis takalaya : deux notions au même profil ont des vecteurs proches."""
from __future__ import annotations

import takalaya

from intellect.plongements import Plongements, calculer, recoupement


def test_profils_identiques_vecteurs_proches():
    t = takalaya.Takalaya("en", structure=0, stats=1, nature=2, derived=3)
    assoc = t.role("assoc")   # ancien module : le réservé 2 ; V3 : « assoc » n'est plus réservé (D84), `role` le crée
    mots = {w: t.intern(w) for w in ["auto", "voiture", "velo", "roue", "moteur", "volant", "pedale", "guidon", "banane", "jaune", "fruit", "sucre"]}
    for a in ("auto", "voiture"):
        for b, n in (("roue", 10), ("moteur", 8), ("volant", 6)):
            t.accumulate(mots[a], assoc, mots[b], n)
    for b, n in (("roue", 10), ("pedale", 9), ("guidon", 7)):
        t.accumulate(mots["velo"], assoc, mots[b], n)
    for b in ("jaune", "fruit", "sucre"):
        t.accumulate(mots["banane"], assoc, mots[b], 5)
    t.sleep()
    ids, vecteurs, infos = calculer(t, dimension=4, iterations=4)
    pl = Plongements(ids, vecteurs)
    assert infos["notions"] >= 4 and vecteurs.shape[1] == 4
    voisins = [t.name(i) for i, _ in pl.voisins(mots["auto"], 3)]
    assert voisins[0] == "voiture"                                  # le même profil : le plus proche
    assert voisins.index("velo") < voisins.index("banane")          # velo partage « roue » ; banane ne partage rien
    # (seules les notions à ≥ 3 liens sortants ont un vecteur : auto, voiture, velo, banane — les cibles n'en ont pas)
    r = recoupement(t, pl, "auto", 3)
    assert r["recoupement"] >= 1 and "voiture" in r["communs"]
