"""Vérifie le lecteur au niveau du paragraphe (PLAN-INTELLECT §8.8 étape 3) : le jeu (`jeux/supervision_paragraphe.py`), le modèle
(`ingestion/lecteur_paragraphe.py`, un réseau minuscule sur le processeur) et la mesure (`ingestion/entrainer_lecteur_paragraphe.py`).

Chaque cas est un paragraphe écrit comme ceux de 2Wiki, avec ce qu'on attend : les mentions et leur entité, les marques « coréférence » et
« fusion », les paires ignorées, les étiquettes BIO, les paires de mentions les plus proches, la lecture d'un paragraphe plus long que la
fenêtre, la comparaison des noms et le jugement d'un fait écrit.
"""
from __future__ import annotations

import numpy as np
import pytest

from ingestion import entrainer_lecteur_paragraphe as elp
from ingestion import lecteur_paragraphe as lp
from ingestion.lecteur import TablePlongements
from jeux import supervision_paragraphe as sp

PHRASES_XAWERY = ["Xawery Żuławski (born 22 December 1971 in Warsaw) is a Polish film director.",
                  "In 1995 he graduated National Film School in Łódź.",
                  "He is the son of actress Małgorzata Braunek and director Andrzej Żuławski."]
FAITS_XAWERY = [("Xawery Żuławski", "mother", "Małgorzata Braunek"), ("Xawery Żuławski", "date of birth", "22 December 1971")]


def _texte_des_mentions(ligne: dict) -> dict[str, int]:
    return {ligne["texte"][d:f]: e for d, f, _, e in ligne["mentions"]}


def test_aligner_un_article_de_personne():
    ligne = sp.aligner_paragraphe("Xawery Żuławski", PHRASES_XAWERY, FAITS_XAWERY, {2})
    m = _texte_des_mentions(ligne)
    assert m["Xawery Żuławski"] == 0 and m["he"] == 0 and m["He"] == 0       # le titre et ses pronoms
    assert m["Małgorzata Braunek"] != m["Andrzej Żuławski"] != 0
    assert "Łódź" in m and "National Film School" in m                         # « Łódź. He » n'est pas un nom
    faits = {(r, coref) for _, r, _, coref, *_ in ligne["faits"]}
    assert ("mother", True) in faits                                            # « He is the son of … » : coréférence
    assert ("date of birth", False) in faits
    assert [0, m["Warsaw"]] in ligne["ignorer"]                                 # « born … in Warsaw » : annoncé, pas un négatif


def test_aligner_une_oeuvre_et_les_noms_courts():
    phrases = ["Il ladro di Bagdad is a 1961 film.", "This film was written by Nino Stresa and directed by Giuseppe Vari.",
               "Vari later moved to Rome."]
    ligne = sp.aligner_paragraphe("Il ladro di Bagdad (film)", phrases, [("Il ladro di Bagdad", "director", "Giuseppe Vari")], set())
    m = _texte_des_mentions(ligne)
    assert m["This film"] == 0                                                  # la description se rattache au titre
    assert m["Vari"] == m["Giuseppe Vari"]                                      # le nom de famille seul
    (h, r, t, coref, fusion, *_), = ligne["faits"]
    assert (h, r, t == m["Giuseppe Vari"], coref) == (0, "director", True, True)


def test_noms_propres_et_rattachement():
    texte = "Directed by Gillian Armstrong, it is about Orry- Kelly. Yu's film. Cleopatra I of Egypt ruled Egypt."
    noms = [texte[d:f] for d, f in sp.noms_propres(texte)]
    assert "Orry- Kelly" in noms and "Yu" in noms and "Gillian Armstrong" in noms and "Directed" not in noms
    ligne = sp.aligner_paragraphe("Ptolemy VI Philometor", ["Ptolemy VI Philometor was a son of Cleopatra I of Egypt.",
                                                            "Ptolemy VI died in Syria, far from Egypt."],
                                  [("Ptolemy VI", "place of death", "Syria")], set())
    m = _texte_des_mentions(ligne)
    assert m["Ptolemy VI"] == 0                                                 # un nom qui ouvre le titre est le titre
    assert m["Egypt"] != m["Cleopatra I of Egypt"]                              # « Egypt » n'est pas le nom court de Cléopâtre
    assert ligne["faits"][0][:3] == [0, "place of death", m["Syria"]]
    texte = "He was the son of James Tuchet, 5th Baron Audley, born in Paris, France, under Caliph al-Walid I."
    noms = [texte[d:f] for d, f in sp.noms_propres(texte)]
    assert "James Tuchet, 5th Baron Audley" in noms and "Paris" in noms and "France" in noms and "Caliph al-Walid I" in noms


def test_nom_de_famille_du_titre():
    ligne = sp.aligner_paragraphe("Adolph Menzel", ["Adolph Friedrich Erdmann von Menzel (1815 – 1905) was a German artist.",
                                                    "Later known as Adolph von Menzel, he was knighted.", "Menzel lived in Berlin."], [], set())
    m = _texte_des_mentions(ligne)
    assert m["Menzel"] == 0 and m["Adolph von Menzel"] == 0 and m["Adolph Friedrich Erdmann von Menzel"] == 0
    ligne = sp.aligner_paragraphe("Mario Bava", ["Mario Bava was an Italian director.", "His son, Lamberto Bava, was a director.",
                                                 "Bava died in Rome."], [], set())
    assert _texte_des_mentions(ligne)["Bava"] != 0                              # deux Bava : le nom seul reste ambigu


@pytest.fixture(scope="module")
def table():
    return TablePlongements(["film", "directed"], np.ones((2, 128), np.float16))


def test_encoder_ligne_etiquettes(table):
    ligne = sp.aligner_paragraphe("Xawery Żuławski", PHRASES_XAWERY, FAITS_XAWERY, {2})
    p = lp.encoder_ligne(ligne, table)
    assert p.mentions[0] == (1, p.decalage - 1, lp.INDICE_GENRE["titre"], 0)
    jetons = [j for j, _, _ in p.jetons]
    k = jetons.index("Małgorzata")
    assert p.etiquettes[p.decalage + k] == 1 and p.etiquettes[p.decalage + k + 1] == 2      # B-nom, I-nom
    assert (p.etiquettes[:p.decalage] == lp.IGNORE).all()
    assert lp.decoder_etiquettes([0, 1, 2, 0, 3, 4, 4, 2]) == [(1, 3, 0), (4, 7, 1), (7, 8, 0)]


def test_paires_de_mentions_proches_d_abord(table):
    ligne = sp.aligner_paragraphe("Il ladro di Bagdad (film)", ["Il ladro di Bagdad is a 1961 film.",
                                                                "This film was directed by Giuseppe Vari."],
                                  [("Il ladro di Bagdad", "director", "Giuseppe Vari")], set())
    p = lp.encoder_ligne(ligne, table)
    t = lp.tableaux_du_lot([p])
    qui = t["r_qui"]
    vari = next(e for d, f, _, e in ligne["mentions"] if ligne["texte"][d:f] == "Giuseppe Vari")
    k = qui.index((0, 0, vari))
    premieres = t["r_paires"][k, 0]
    assert p.mentions[premieres[0]][2] == lp.INDICE_GENRE["description"]      # « This film » × « Giuseppe Vari » avant le titre
    assert t["r_distances"][k][t["r_masque"][k]][-1] == lp.SEAU_TITRE
    assert t["r_etiquettes"][k, lp.INDICE_RELATION["director"]] == 1.0
    assert t["c_cibles"].shape[1] == lp.ANTECEDENTS_MAX + 2


def test_regrouper():
    K = lp.ANTECEDENTS_MAX
    scores = np.full((3, K + 2), -5.0)
    scores[0, 1] = 3.0            # « He » → le titre
    scores[1, 0] = 1.0            # « Paris » → nouvelle
    scores[2, K + 1] = 4.0        # « it » → la mention précédente (« Paris »)
    genres = [lp.INDICE_GENRE[g] for g in ("titre", "pronom", "nom", "pronom")]
    assert lp.regrouper(scores, genres) == [0, 0, 1, 1]


def test_lecture_de_bout_en_bout_et_fenetres(table, tmp_path):
    import torch
    reseau = lp.construire_reseau(table, d=32, couches=1, tetes=2)
    ligne = sp.aligner_paragraphe("Xawery Żuławski", PHRASES_XAWERY, FAITS_XAWERY, {2})
    t = lp.tenseurs(lp.tableaux_du_lot([lp.encoder_ligne(ligne, table)], echantillonner=True), "cpu")
    p = elp.pertes(reseau, t)
    (p["etiquettes"] + p["regroupement"] + p["faits"]).backward()
    chemin = tmp_path / "minuscule.pt"
    torch.save({"etat": reseau.state_dict(), "config": {"d": 32, "couches": 1, "tetes": 2}, "seuils": {}, "table_mots": table.mots,
                "table_vecteurs": table.vecteurs}, chemin)
    lecteur = lp.LecteurParagraphe.charger(chemin, appareil="cpu")
    long = " ".join(["He was born in Warsaw in 1971."] * 120)        # ≈ 960 jetons : deux fenêtres et plus
    lectures = lecteur.lire([("Xawery Żuławski", " ".join(PHRASES_XAWERY)), ("Xawery Żuławski", long)])
    assert lectures[0].entites[0]["nom"] == "Xawery Żuławski" and lectures[1].titre == "Xawery Żuławski"
    assert all(0 <= d < f <= len(long) for d, f, _, _ in lectures[1].mentions)


def test_comparer_et_juger():
    assert elp.correspond("american", "United States") and elp.correspond("d:1886-03-23", "March 23, 1886")
    assert elp.correspond("1886", "March 23, 1886") and not elp.correspond("1887", "March 23, 1886")
    assert not elp.correspond("st austell cornwall", "St Austell") and elp.correspond("Bradbury", "Robert North Bradbury")
    paragraphes = [{"titre": "Pervert!", "faits": [[0, "director", 1, False, False, "Pervert!", "Jonathan Yudis"]]}]
    ecrits = {"Pervert!": [("Pervert!", True, "director", "Jonathan Yudis"), ("Pervert!", True, "director", "Mary Carey"),
                           ("Pervert!", True, "publication date", "2005")]}
    d = elp.juger(paragraphes, ecrits)["tous"]["par_relation"]["director"]
    assert (d["preuves"], d["trouves"], d["juges"], d["justes"]) == (1, 1, 2, 1)
    assert elp.juger(paragraphes, ecrits)["tous"]["par_relation"]["publication date"]["juges"] == 0     # case hors preuve : pas jugée
    seuils = elp.caler_seuils(np.array([[0.9] * 26, [0.8] * 26, [0.7] * 26]), np.array([[1] * 26, [1] * 26, [0] * 26]), minimum=0.1)
    assert seuils["director"] == pytest.approx(0.8)


def test_regle_ecrit_les_faits_du_paragraphe(monkeypatch):
    from ingestion import identite
    from ingestion.regles import lecteur_paragraphe as rlp
    monkeypatch.setenv("CORTEX_LECTEURS", "union")
    faits = [["titre", "director", "Giuseppe Vari", "nom", 0.98], ["titre", "publication date", "1961", "date", 0.97],
             ["titre", "country of origin", "Italian", "nom", 0.95], ["titre", "composer", "Nino Rota", "nom", 0.2]]
    seuils = {"director": 0.5, "publication date": 0.5, "country of origin": 0.5, "composer": 0.5}
    rlp.forcer_documents({"Il ladro di Bagdad (film)": {"faits": faits}}, seuils, {"director": {"precision": 0.98, "juges": 500}})
    try:
        with identite.avec_index(None):
            evenements, liens = rlp.regle([], "Il ladro di Bagdad (film)")
        assert ("direct", [("agent", "giuseppe vari"), ("patient", "il ladro di bagdad")], False) in evenements
        assert ("il ladro di bagdad", "publication", "d:1961-00-00") in liens
        assert any(lien[:2] == ("il ladro di bagdad", "pays") for lien in liens)
        assert not any(ev[0] == "compose" for ev in evenements)                 # sous le seuil
        monkeypatch.setenv("CORTEX_LECTEURS", "arbitrage")
        assert not rlp.ecrit_par_la_phrase("director") and rlp.ecrit_par_la_phrase("composer")
        with identite.avec_index(None):
            evenements, liens = rlp.regle([], "Il ladro di Bagdad (film)")
        assert evenements and not liens                                         # seul director lui est confié
        monkeypatch.setenv("CORTEX_LECTEURS", "phrase")
        assert rlp.regle([], "Il ladro di Bagdad (film)") == ([], [])
    finally:
        rlp.forcer_documents(None)
