"""Vérifie l'audit du banc (mesures/audit_banc.py) : le tirage, la lecture des jugements, les parts et l'estimation."""
from __future__ import annotations

from mesures.audit_banc import estimer, etiquette, lire_jugements, parts_de, tirer, wilson


def faits_inventes() -> list[dict]:
    return [{"q": i, "f": 0, "verdict": v, "sujet": f"S{i}", "relation": "director", "objet": f"O{i}"}
            for i, v in enumerate(["non écrit"] * 50 + ["écrit faux"] * 20 + ["écrit juste"] * 30)]


def test_tirage_fixe_et_par_verdict():
    faits = faits_inventes()
    a = tirer(faits, {"non écrit": 10, "écrit faux": 5, "écrit juste": 5})
    b = tirer(faits, {"non écrit": 10, "écrit faux": 5, "écrit juste": 5})
    assert [x["q"] for x in a] == [x["q"] for x in b] and len(a) == 20
    assert a[0]["id"] == "nonecrit-000" and sum(x["verdict"] == "écrit faux" for x in a) == 5


def test_jugements_et_parts(tmp_path):
    chemin = tmp_path / "j.tsv"
    chemin.write_text("# commentaire\nnonecrit-000\toui\t« directed by »\necritfaux-000\tnon\t[juste] autre graphie\n", encoding="utf-8")
    j = lire_jugements(chemin)
    assert j["nonecrit-000"][0] == "oui" and etiquette(j["ecritfaux-000"][1]) == "juste"
    lignes = [{"verdict": "écrit faux", "jugement": "oui", "justification": ""},
              {"verdict": "écrit faux", "jugement": "partiel", "justification": "[homonyme]"},
              {"verdict": "écrit faux", "jugement": "non", "justification": "[juste] x"},
              {"verdict": "écrit faux", "jugement": "non", "justification": "[manque] y"}]
    p = parts_de(lignes)
    assert p == {"juste": 0.25, "faux": 0.375, "manque": 0.375, "hors": 0.0}


def test_estimation():
    lignes = ([{"verdict": "non écrit", "jugement": "oui", "justification": ""}] * 3 + [{"verdict": "non écrit", "jugement": "non", "justification": ""}]
              + [{"verdict": "écrit juste", "jugement": "oui", "justification": ""}] * 4
              + [{"verdict": "écrit faux", "jugement": "oui", "justification": ""}, {"verdict": "écrit faux", "jugement": "non", "justification": "[hors]"}])
    e = estimer({"non écrit": 400, "écrit juste": 1000, "écrit faux": 100}, lignes, tirages=50)
    # J = 1000, F = 50, M = 300 → rappel 1000 / 1350, précision 1000 / 1050
    assert abs(e["rappel"] - 1000 / 1350) < 1e-9 and abs(e["precision"] - 1000 / 1050) < 1e-9
    assert e["rappel_intervalle"][0] <= e["rappel"] <= e["rappel_intervalle"][1]
    bas, haut = wilson(240, 300)
    assert 0.75 < bas < 0.76 and 0.84 < haut < 0.85
