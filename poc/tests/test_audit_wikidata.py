"""Tests de l'audit du corrigé V2 (poc/mesures/audit_wikidata.py) : la phrase marquée, la lecture des jugements, le bruit mesuré.

Cas : trois faits « place of birth » jugés oui, non, oui (bruit 1/3), dont un écarté par le filtre (le sujet n'est pas dans la phrase) ;
deux négatifs, l'un faux (la phrase dit une relation).
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import mesures.audit_wikidata as audit  # noqa: E402


def test_marquer():
    assert audit.marquer("He was born in Warsaw", 15, 21, (0, 2)) == "{{He}} was born in [[Warsaw]]"


def test_mesurer(tmp_path, monkeypatch):
    monkeypatch.setattr(audit, "DOSSIER_AUDIT", tmp_path)
    monkeypatch.setattr(audit, "JUGEMENTS", tmp_path)
    fait = {"pid": "P19", "relation": "place of birth", "sorte": "sujet", "sujet_dans_la_phrase": "nom", "phrase": "Smith was born in Warsaw",
            "position": {"debut": 18, "fin": 24}}
    fiches = [{"id": "a", "strate": "frequente", "fait": fait}, {"id": "b", "strate": "frequente", "fait": dict(fait, sujet_dans_la_phrase="aucun")},
              {"id": "c", "strate": "frequente", "fait": fait}, {"id": "n1", "strate": "negatif"}, {"id": "n2", "strate": "negatif"}]
    (tmp_path / "vague1.fiches.jsonl").write_text("\n".join(json.dumps(x) for x in fiches), encoding="utf-8")
    (tmp_path / "audit_wikidata.vague1.jugements.tsv").write_text("# commentaire\na\toui\t\nb\tnon\tmoved\nc\toui\t\nn1\toui\tmarried\n"
                                                                  "n2\tnon\t\n", encoding="utf-8")
    r = audit.mesurer(1)
    assert r["bruit_global"] == 0.333 and r["bruit_apres_filtre"] == 0.0
    assert r["par_relation"]["P19 place of birth"]["gardes"] == 2
    assert r["negatifs_faux"] == 0.5
