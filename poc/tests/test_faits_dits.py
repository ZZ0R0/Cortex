"""Le score d'ingestion exact (`mesures/faits_dits.py`, PLAN §8.15) : un fait jugé garde son jugement, un fait non jugé est compté à part."""

from mesures import faits_dits as fd


def _fait(sujet, relation, objet, verdict, titre=""):
    return {"sujet": sujet, "relation": relation, "objet": objet, "verdict": verdict, "titre": titre}


JUGEMENTS = {
    fd.cle_du_fait({"sujet": "Lajos Batthyány", "relation": "place of death", "objet": "Pest", "titre": "Lajos Batthyány"}):
        {"jugement": "oui", "sujet": "Lajos Batthyány", "relation": "place of death", "objet": "Pest", "titre": "Lajos Batthyány", "source": "t1"},
    fd.cle_du_fait({"sujet": "Boris Nemtsov", "relation": "place of birth", "objet": "Sochi", "titre": "Boris Nemtsov"}):
        {"jugement": "non", "sujet": "Boris Nemtsov", "relation": "place of birth", "objet": "Sochi", "titre": "Boris Nemtsov", "source": "t2"},
    fd.cle_du_fait({"sujet": "Alfonso V of León", "relation": "place of death", "objet": "Viseu", "titre": "Alfonso V of León"}):
        {"jugement": "partiel", "sujet": "Alfonso V of León", "relation": "place of death", "objet": "Viseu", "titre": "Alfonso V of León",
         "source": "t3"},
}


def test_score_dits_et_partiels():
    faits = [_fait("Blind Shaft", "director", "Li Yang", "écrit juste")] * 6 + [
        _fait("X", "date of death", "1949", "écrit faux"),
        _fait("Lajos Batthyány", "place of death", "Pest", "non écrit", "Lajos Batthyány"),
        _fait("Boris Nemtsov", "place of birth", "Sochi", "non écrit", "Boris Nemtsov"),
        _fait("Alfonso V of León", "place of death", "Viseu", "non écrit", "Alfonso V of León"),
        _fait("Y", "father", "Z", "absent des paragraphes"),
    ]
    s = fd.score_ingestion(faits, JUGEMENTS)
    assert s["dits"] == 6 + 1 + 1                       # écrit juste + écrit faux + non écrit dit ; Nemtsov et l'absent sont dehors
    assert s["score_dits"] == round(6 / 8, 4)
    assert s["dits_avec_partiels"] == 9 and s["score_avec_partiels"] == round(6 / 9, 4)
    assert s["non_juge"] == 0


def test_fait_non_juge_compte_a_part():
    faits = [_fait("Blind Shaft", "director", "Li Yang", "écrit juste"), _fait("Nouveau", "employer", "Harvard", "non écrit", "Nouveau")]
    s = fd.score_ingestion(faits, JUGEMENTS)
    assert s["non_juge"] == 1 and s["dits"] == 1 and s["score_dits"] == 1.0
    assert s["borne_basse_dits"] == 0.5


def test_repli_sans_titre():
    """Le jugement d'un fait dont le titre porteur a changé est retrouvé par ses trois noms."""
    faits = [_fait("Lajos Batthyány", "place of death", "Pest", "non écrit", "Autre titre")]
    assert fd.score_ingestion(faits, JUGEMENTS)["non_ecrit_oui"] == 1


def test_fichier_aller_retour(tmp_path):
    chemin = tmp_path / "j.tsv"
    fd.ecrire_jugements(list(JUGEMENTS.values()), chemin)
    relus = fd.charger_jugements(chemin)
    assert {k: v["jugement"] for k, v in relus.items()} == {k: v["jugement"] for k, v in JUGEMENTS.items()}


def test_jugements_du_depot_complets_sur_canonique6():
    """Le fichier commité se relit (une clé, un jugement) et n'a que des jugements admis."""
    j = fd.charger_jugements()
    assert len(j) >= 1800 and {v["jugement"] for v in j.values()} <= set(fd.JUGEMENTS_ADMIS)
