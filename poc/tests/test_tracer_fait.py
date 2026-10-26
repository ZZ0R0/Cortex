"""Vérifie le traceur de faits (mesures/tracer_fait.py) : la correspondance nom ↔ mot, la phrase de l'arbre, et un rejeu complet."""
from __future__ import annotations

from pathlib import Path

from cortex.analyse import analyser
from cortex.extraction import Mot
from mesures.tracer_fait import (Rejoueur, correspond, distance, formes_du_nom, graphie_fautive, parts_d_analyse, phrase_cible,
                                 tracer)


def rejoueur_sur(paragraphes: dict[str, str]) -> Rejoueur:
    """Un rejoueur sans disque : les paragraphes donnés, analysés par spaCy, sans groupes nominaux connus."""
    r = Rejoueur(dossier_parts=Path("/inexistant"), fichier_titres=Path("/inexistant"), groupes=set())
    mots = dict(zip(paragraphes, analyser(list(paragraphes.values()))))
    r.mots_du_paragraphe = lambda titre: mots.get(titre)   # type: ignore[method-assign]
    return r


def test_correspondance_des_noms():
    assert correspond("maung wunna", "Wunna", None, False)                    # le mot contient tout le nom
    assert correspond("charles saunders", "Charles Saunders (director)", None, False)
    assert not correspond("three- mile limit", "Outside the Three-Mile Limit", None, False)   # une partie du titre : coupé
    assert not correspond("cooper", "Tommy Cooper", None, False)              # le nom de famille seul : une coréférence non ramenée
    assert not correspond("frederick iii of sicily", "Frederick II", None, False)
    assert correspond("d:1995-03-20", "March 20, 1995", None, True) and correspond("d:1995-00-00", "1995", None, True)
    assert not correspond("d:1995-04-20", "March 20, 1995", None, True)
    assert correspond("blind shaft", "Blind Shaft", "Blind Shaft", False)
    assert graphie_fautive("mrinal sen.", "Mrinal Sen") and graphie_fautive("matira manisha man", "Matira Manisha")
    assert not graphie_fautive("mrinal sen", "Mrinal Sen")


def test_absorption_propre_et_fautive():
    mots = [Mot("Yale University", "yale university", "PROPN", "pobj", -1),
            Mot("assumption parish louisiana us", "assumption parish louisiana us", "PROPN", "pobj", -1),
            Mot("german horror film", "german horror film", "NOUN", "attr", -1)]
    exacts, propres, fautifs = formes_du_nom(mots, {0, 1, 2}, "Yale", None, False)
    assert 0 in exacts | propres and 1 not in exacts | propres                 # « yale university » est Yale écrit plus long
    _, propres, _ = formes_du_nom(mots, {2}, "German", None, False)
    assert not propres                                                       # un groupe nominal commun n'est pas le nom
    _, _, fautifs = formes_du_nom(mots, {1}, "Assumption Parish", None, False)
    assert not fautifs or "assumption parish louisiana us" in fautifs


def test_phrase_et_distance():
    mots = next(analyser(["He was born in Paris. He died in Rome."]))
    cible = phrase_cible(mots, "He died in Rome.")
    assert {mots[i].base for i in cible} >= {"die", "rome"} and "paris" not in {mots[i].base for i in cible}
    he = {i for i in cible if mots[i].base.lower() in ("he", "-pron-")}
    rome = {i for i in cible if mots[i].base == "rome"}
    assert distance(mots, he, rome) == 3                                     # he → die → in → rome
    paris = {i for i, m in enumerate(mots) if m.base == "paris"}
    assert distance(mots, rome, paris) is None                               # deux phrases de l'arbre


def test_rejeu_complet_fait_emis():
    """« Tangled Destinies … directed by Frank R. Strayer » : le rejeu émet direct{patient: tangled destinies, agent: frank r. strayer}, la base
    neuve l'a ; sans base canonique pour comparer, le verdict est « rejeu ≠ base » (le code actuel l'écrit)."""
    titre, phrase = "Tangled Destinies", "Tangled Destinies is a 1932 American film directed by Frank R. Strayer."
    r = rejoueur_sur({titre: phrase})
    question = {"context": [[titre, [phrase]]], "evidences": [[titre, "director", "Frank R. Strayer"]]}
    t = tracer(r, question, titre, "director", "Frank R. Strayer", titre, phrase, "article du sujet, sujet nommé")
    assert t["rejeu_fidele"] is True
    assert t["verdict"] == "rejeu ≠ base", t
    assert [e["etape"] for e in t["etapes"]][:3] == ["spaCy", "dates", "noms propres"]


def test_parts_d_analyse_sans_les_fichiers_du_lecteur(tmp_path):
    for nom in ("part0000.gz", "part0001.gz", "part0000.lecteur.jsonl.gz"):
        (tmp_path / nom).write_bytes(b"")
    assert [p.name for p in parts_d_analyse(tmp_path)] == ["part0000.gz", "part0001.gz"]


def test_rejoueur_declare_les_noms_a_chiffres(tmp_path):
    from cortex import comptage
    titres = tmp_path / "titres.txt"
    titres.write_text("45 Fathers\nBlind Shaft\n", encoding="utf-8")
    avant = set(comptage.NOMS_A_CHIFFRES)
    try:
        Rejoueur(dossier_parts=Path("/inexistant"), fichier_titres=titres, groupes=set())
        assert comptage.forme_utile("45 fathers")
    finally:
        comptage.NOMS_A_CHIFFRES.clear()
        comptage.NOMS_A_CHIFFRES.update(avant)
