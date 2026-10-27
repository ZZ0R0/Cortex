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


# ── le lecteur V2 (PLAN §8.13) : le jeu Wikipédia × Wikidata, négatifs explicites, 101 classes ──

TEXTE_MESQUITE = "Mesquite is a city in Clark County, Nevada. Its population was 15,276 in 2010. Mesquite lies near Paris and Paris."


def _ligne_v2() -> dict:
    """Une ligne au format de `jeux/wikidata_aligner.paragraphe_au_format` : titre Mesquite, un fait gardé (located in → Clark County), un
    fait non gardé sur la même paire (country → Clark County), un fait hors des 100 (« taxon common name » → « autre »), une population, un négatif gardé (Mesquite,
    Paris) et deux « Paris » non résolus (une seule entité après fusion)."""
    t = TEXTE_MESQUITE
    clark, nevada, pop = t.index("Clark County"), t.index("Nevada"), t.index("15,276")
    p1, p2 = t.index("Paris"), t.rindex("Paris")
    return {"titre": "Mesquite, Nevada", "qid": "Q1", "paragraphe": 0, "texte": t, "phrases": [],
            "mentions": [[0, 8, "nom", 0], [clark, clark + 12, "nom", 1], [nevada, nevada + 6, "nom", 2], [pop, pop + 6, "valeur", 3],
                         [p1, p1 + 5, "nom", 4], [p2, p2 + 5, "nom", 5]],
            "entites": [{"nom": "Mesquite, Nevada", "genre": "titre", "qid": "Q1"}, {"nom": "Clark County", "genre": "nom", "qid": "Q2"},
                        {"nom": "Nevada", "genre": "nom", "qid": "Q3"}, {"nom": "15,276", "genre": "valeur", "valeur": "+15276"},
                        {"nom": "Paris", "genre": "nom", "qid": None}, {"nom": "Paris", "genre": "nom", "qid": None}],
            "faits": [[0, "located in the administrative territorial entity", 1, False, False, "Mesquite", "Clark County", "P131", True],
                      [0, "country", 1, False, False, "Mesquite", "Clark County", "P17", False],
                      [1, "taxon common name", 2, False, False, "Clark County", "Nevada", "P1843", True],
                      [0, "population", 3, False, False, "Mesquite", "15,276", "P1082", True]],
            "ignorer": [], "negatifs": [[0, 4, True], [1, 4, False]], "negatifs_explicites": True}


def test_encoder_ligne_v2(table):
    p = lp.encoder_ligne(_ligne_v2(), table, lp.SCHEMA_V2)
    s = lp.SCHEMA_V2
    assert p.explicite and p.faits[(0, 1)] == {s.indice_relation["located in the administrative territorial entity"]}
    assert p.faits[(1, 2)] == {s.indice_relation["autre"]} and p.faits[(0, 3)] == {s.indice_relation["population"]}
    assert p.incertains[(0, 1)] == {s.indice_relation["country"]}
    date_2010 = len(p.entites_genre) - 1                             # « 2010 », non aligné : une date négative ajoutée
    assert p.negatifs == {(0, 4), (0, date_2010)}
    assert [m[3] for m in p.mentions].count(4) == 2                  # les deux « Paris » non résolus : une entité
    jetons = [j for j, _, _ in p.jetons]
    assert p.etiquettes[p.decalage + jetons.index("2010")] == 1 + 2 * lp.SCHEMA_V2.indice_genre["date"]
    assert p.etiquettes[p.decalage + jetons.index("Its")] == lp.IGNORE       # un pronom aussi
    assert p.etiquettes[p.decalage + jetons.index("city")] == lp.ETIQUETTE_HORS
    t = lp.tableaux_du_lot([p])
    paires = set(t["r_qui"])
    assert p.negatifs_faibles == {(1, 4)}                            # le négatif non gardé : un négatif faible ; (0, 4) est déjà gardé
    assert paires == {(0, 0, 1), (0, 0, 3), (0, 1, 2), (0, 0, 4), (0, 0, date_2010), (0, 1, 4)}     # seules les paires listées
    ligne = _ligne_v2()
    ligne["negatifs"] = []
    assert lp.encoder_ligne(ligne, table, lp.SCHEMA_V2).negatifs_faibles == {(0, 4)}   # « Paris », non résolu : négatif faible du sujet
    k = t["r_qui"].index((0, 1, 4))
    assert t["r_poids"][k, 0] == pytest.approx(lp.POIDS_NEGATIF_FAIBLE)
    k = t["r_qui"].index((0, 0, 1))
    assert t["r_poids"][k, s.indice_relation["country"]] == 0 and t["r_poids"][k, s.indice_relation["director"]] == 1
    k = t["r_qui"].index((0, 0, 3))
    assert t["r_classes"][k, s.indice_relation["population"]] and not t["r_classes"][k, s.indice_relation["director"]]


def test_ligne_v1_sous_le_schema_v2(table):
    ligne = sp.aligner_paragraphe("Xawery Żuławski", PHRASES_XAWERY, FAITS_XAWERY, {2})
    p = lp.encoder_ligne(ligne, table, lp.SCHEMA_V2)
    t = lp.tableaux_du_lot([p])
    s = lp.SCHEMA_V2
    assert not p.explicite and t["r_poids"][:, s.indice_relation["instance of"]].sum() == 0      # V1 ne juge pas les relations nouvelles
    assert t["r_poids"][:, s.indice_relation["mother"]].sum() > 0 and t["r_etiquettes"][:, s.indice_relation["mother"]].sum() == 1


def test_tirage_equilibre():
    # 6 paragraphes : 0–3 n'ont que « country » (0), 4 a « mother » (1) et country, 5 n'a que des négatifs
    index = {"debuts": np.array([0, 1, 2, 3, 4, 6, 6]), "relations": np.array([0, 0, 0, 0, 1, 0], np.uint8),
             "negatifs": np.array([0, 0, 0, 0, 0, 3])}
    choisis = elp.tirage_equilibre(index, 2, plafond=2, graine=0, part_sans_fait=1.0)
    assert 4 in choisis and 5 in choisis                                   # mother est rare : pris ; le paragraphe à négatifs aussi
    assert len([i for i in choisis if i < 4]) == 1                         # country : 1 (paragraphe 4) + 1 tiré = le plafond 2
    assert elp.comptes_du_tirage(index, choisis, 2).tolist() == [2, 1]


def test_morceaux_du_document():
    from ingestion.passe_lecteur_paragraphe import morceaux_du_document, objet_lisible
    assert morceaux_du_document("Court.  Texte.", longueur=100) == ["Court.  Texte."]
    long = ("Anarchism is a philosophy of the left wing.  History  Humans have lived without states for a long time.  "
            "1984 births Living people")
    assert morceaux_du_document(long, longueur=20) == ["Anarchism is a philosophy of the left wing.",
                                                       "Humans have lived without states for a long time."]
    assert not objet_lisible("the", "nom") and not objet_lisible("45", "nom") and objet_lisible("Toruń", "nom")
    assert objet_lisible("1714", "date")


def test_modele_v2_charge_et_lit(table, tmp_path):
    import torch
    reseau = lp.construire_reseau(table, d=32, couches=1, tetes=2, schema="v2")
    assert reseau.tete_relations[-1].out_features == 101 and reseau.hache.num_embeddings == lp.SEAUX_V2
    t = lp.tenseurs(lp.tableaux_du_lot([lp.encoder_ligne(_ligne_v2(), table, lp.SCHEMA_V2)], echantillonner=True), "cpu")
    p = elp.pertes(reseau, t)
    (p["etiquettes"] + p["regroupement"] + p["faits"]).backward()
    chemin = tmp_path / "v2.pt"
    torch.save({"etat": reseau.state_dict(), "config": {"d": 32, "couches": 1, "tetes": 2, "schema": "v2"}, "seuils": {"autre": 0.0},
                "table_mots": table.mots, "table_vecteurs": table.vecteurs}, chemin)
    lecteur = lp.LecteurParagraphe.charger(chemin, appareil="cpu")
    assert lecteur.schema is lp.SCHEMA_V2
    lecture = lecteur.lire([("Mesquite, Nevada", TEXTE_MESQUITE)])[0]
    assert all(r != "autre" for _, r, _, _ in lecture.faits)              # « autre » n'est jamais écrit


def test_regle_ecrit_les_relations_v2(monkeypatch):
    from ingestion import identite
    from ingestion.regles import lecteur_paragraphe as rlp
    monkeypatch.setenv("CORTEX_LECTEURS", "union")
    faits = [["titre", "contains the administrative territorial entity", "Bunkerville", "nom", 0.9],
             ["titre", "population", "15,276", "valeur", 0.9], ["titre", "occupation", "Politician", "nom", 0.9],
             ["titre", "inception", "1880", "date", 0.9], ["titre", "population", "Paris", "nom", 0.9]]
    seuils = {r: 0.5 for r in ("contains the administrative territorial entity", "population", "occupation", "inception")}
    try:
        for schema, attendu in (("v2", True), ("v1", False)):
            rlp.forcer_documents({"Clark County, Nevada": {"faits": faits}}, seuils, {}, schema)
            with identite.avec_index(None):
                _, liens = rlp.regle([], "Clark County, Nevada")
            assert (("clark county nevada", "contient", "bunkerville") in liens) is attendu
            assert (("bunkerville", "dans", "clark county nevada") in liens) is attendu
            assert (("clark county nevada", "population", "15276") in liens) is attendu
            assert (("clark county nevada", "identite", "politician") in liens) is attendu
            assert not any(lien[1] == "population" and "paris" in lien[2] for lien in liens)   # un nom n'est pas une valeur
        assert any(lien[1] == "moment" for lien in liens)                                     # inception : l'écriture V1, inchangée
    finally:
        rlp.forcer_documents(None)
    monkeypatch.setenv(rlp.VARIABLE_DOSSIER, "lecteur_paragraphe_v2")
    assert rlp.dossier_des_predictions() == "lecteur_paragraphe_v2"


def test_dossier_par_defaut(monkeypatch, tmp_path):
    from ingestion.regles import lecteur_paragraphe as rlp
    monkeypatch.delenv(rlp.VARIABLE_DOSSIER, raising=False)
    part = tmp_path / "part0000.gz"
    assert rlp.dossier_des_predictions(part) == "lecteur_paragraphe"           # pas de passe V2 pour cette source : le V1
    (tmp_path / "lecteur_paragraphe_v2").mkdir()
    (tmp_path / "lecteur_paragraphe_v2" / "seuils.json").write_text("{}", encoding="utf-8")
    assert rlp.dossier_des_predictions(part) == "lecteur_paragraphe_v2"        # la passe V2 faite : le défaut
    monkeypatch.setenv(rlp.VARIABLE_DOSSIER, "lecteur_paragraphe")
    assert rlp.dossier_des_predictions(part) == "lecteur_paragraphe"           # le témoin V1, forcé


def test_dates_non_alignees_negatives(table):
    ligne = _ligne_v2()
    ligne["texte"] = TEXTE_MESQUITE.replace("in 2010", "in 2010, founded 1880")
    assert [ligne["texte"][d:f] for d, f, _ in lp.dates_et_nombres_negatifs(ligne)] == ["2010", "1880"]
    p = lp.encoder_ligne(ligne, table, lp.SCHEMA_V2)
    nouvelles = {e for e, g in enumerate(p.entites_genre) if g == "date"}
    assert len(nouvelles) == 2 and {(0, e) for e in nouvelles} <= p.negatifs
    jetons = [j for j, _, _ in p.jetons]
    assert p.etiquettes[p.decalage + jetons.index("1880")] == 1 + 2 * lp.SCHEMA_V2.indice_genre["date"]   # B-date


def test_ligne_v1_noms_communs_sans_etiquette(table):
    ligne = sp.aligner_paragraphe("Xawery Żuławski", PHRASES_XAWERY, FAITS_XAWERY, {2})
    p = lp.encoder_ligne(ligne, table, lp.SCHEMA_V2)
    jetons = [j for j, _, _ in p.jetons]
    assert p.etiquettes[p.decalage + jetons.index("director")] == lp.IGNORE
    assert lp.encoder_ligne(ligne, table).etiquettes[p.decalage + jetons.index("director")] == lp.ETIQUETTE_HORS   # V1 : inchangé


def test_calage_avec_negatifs_faibles():
    # 8 justes à 0,9, deux négatifs faibles à 0,8 et 0,7, un négatif à 0,55 : jusqu'à 0,7, 8 / (8 + 2 × 0,5) = 89 % avec les poids,
    # 8 / 10 = 80 % sans
    p = np.array([[0.9]] * 8 + [[0.8], [0.7], [0.55]])
    y = np.array([[1]] * 8 + [[0]] * 3)
    w = np.array([[1.0]] * 8 + [[0.5], [0.5], [1.0]])
    assert elp.caler_seuils(p, y, 0.85, 0.5, relations=("r",), poids_faux=w)["r"] == pytest.approx(0.7)
    assert elp.caler_seuils(p, y, 0.85, 0.5, relations=("r",))["r"] == pytest.approx(0.8)
