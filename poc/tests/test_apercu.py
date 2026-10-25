"""Vérifie `apercu.py` sur un jeu miniature : la part de questions dont une réponse est un titre d'article.

Le cas : un fichier de 4 titres, un jeu NQ-open miniature de 4 questions en deux partages. Une question a sa réponse en
titre exact, une autre en titre à la casse près seulement, une n'a aucune réponse-titre, une n'a pas de réponse du tout.
"""
from __future__ import annotations

import json
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from jeux import apercu


def jeu_nq_miniature(racine):
    dossier = racine / "nq-open" / "nq_open"
    dossier.mkdir(parents=True)
    pq.write_table(pa.table({
        "question": ["who wrote x", "where is y", "when was z", "is it so"],
        "answer": [["Bobby Scott", "Bob Russell"], ["sunset boulevard"], ["14 December 1972"], ["yes"]],
    }), dossier / "train-00000-of-00001.parquet")
    pq.write_table(pa.table({"question": ["what is w"], "answer": [[]]}), dossier / "validation-00000-of-00001.parquet")
    (racine / "nq-open" / "MANIFEST.json").write_text(json.dumps({"nom": "nq-open"}))
    return racine / "nq-open"


def test_mesure_par_partage_et_total(tmp_path):
    titres = tmp_path / "titres.txt"
    titres.write_text("Anarchism\nBob Russell\nSunset Boulevard\n\nAlbedo\nYes\n", encoding="utf-8")
    exacts, minuscules = apercu.charger_titres(titres)
    assert len(exacts) == 5 and "sunset boulevard" in minuscules

    dossier = jeu_nq_miniature(tmp_path / "jeux")
    comptes = apercu.mesurer(apercu.lire_nq_open(dossier), exacts, minuscules)
    # « yes » n'est pas compté comme titre, même si l'article « Yes » existe.
    assert comptes["train"] == {"questions": 4, "avec_reponse": 4, "oui_non": 1, "titre_exact": 1, "titre_casse": 2}
    assert comptes["validation"] == {"questions": 1, "avec_reponse": 0, "oui_non": 0, "titre_exact": 0, "titre_casse": 0}
    assert apercu.total(comptes) == {"questions": 5, "avec_reponse": 4, "oui_non": 1, "titre_exact": 1, "titre_casse": 2}
    assert apercu.partage_de(Path("annotated_fb_data_valid.txt")) == "valid"
    assert apercu.partage_de(Path("validation-00000-of-00001.parquet")) == "validation"


def test_lecteurs_triviaqa_popqa_musique(tmp_path):
    # TriviaQA : la valeur puis les alias, sans doublon.
    d = tmp_path / "triviaqa"
    d.mkdir()
    pq.write_table(pa.table({
        "question": ["q"],
        "answer": [{"value": "Scorpio", "aliases": ["Scorpio", "Skorpio"]}],
    }), d / "validation-00000-of-00001.parquet")
    assert list(apercu.lire_triviaqa(d)) == [("validation", "q", ["Scorpio", "Skorpio"])]
    # PopQA : la liste JSON de la colonne possible_answers.
    d = tmp_path / "popqa"
    d.mkdir()
    (d / "test.tsv").write_text("id\tquestion\tpossible_answers\n1\tq?\t" + json.dumps(["politician", "pol"]) + "\n", encoding="utf-8")
    assert list(apercu.lire_popqa(d)) == [("test", "q?", ["politician", "pol"])]
    # MuSiQue : la réponse puis ses alias.
    d = tmp_path / "musique"
    d.mkdir()
    (d / "musique_ans_v1.0_dev.jsonl").write_text(json.dumps({"question": "q", "answer": "Paris", "answer_aliases": ["Paris, France"]}) + "\n")
    assert list(apercu.lire_musique(d)) == [("dev", "q", ["Paris", "Paris, France"])]


def test_echantillon_a_graine_fixe():
    questions = [("train", f"q{i}", [f"r{i}"]) for i in range(100)]
    a = apercu.echantillon(iter(questions), 5)
    b = apercu.echantillon(iter(questions), 5)
    assert a == b and len(a) == 5 and all(q in questions for q in a)


def test_main_affiche_la_part(tmp_path, capsys):
    titres = tmp_path / "titres.txt"
    titres.write_text("Bob Russell\n", encoding="utf-8")
    jeu_nq_miniature(tmp_path / "jeux")
    assert apercu.main(["nq-open", "--dossier", str(tmp_path / "jeux"), "--titres", str(titres), "--echantillon", "2"]) == 0
    sortie = capsys.readouterr().out
    assert "5 questions" in sortie and "25.0 %" in sortie and "tirées au sort" in sortie
