"""Les mesures honnêtes du 27 octobre 2026 (PLAN-INTELLECT §8.17) : le score d'ingestion symétrique (echantillon_dits.py), le chiffre brut en
premier (banc_extracteur.lisible, tableau.afficher), la cause du changement dans le journal (tableau.py), le test du lecteur V2 sans filtre
(entrainer_lecteur_paragraphe.corrige_v2) et le tirage des faits retirés par le filtre (echantillon_filtre_v2.py)."""

import gzip
import json

from mesures import echantillon_dits, tableau
from mesures.banc_extracteur import lisible


def faits_du_banc():
    """Un banc minuscule : 8 écrit juste, 2 écrit faux, 2 non écrit (un jugé oui, un jugé non), 1 absent."""
    faits = [{"sujet": f"S{i}", "relation": "director", "objet": f"O{i}", "verdict": "écrit juste", "titre": ""} for i in range(8)]
    faits += [{"sujet": "F1", "relation": "father", "objet": "P1", "verdict": "écrit faux", "titre": "F1"},
              {"sujet": "F2", "relation": "father", "objet": "P2", "verdict": "écrit faux", "titre": "F2"},
              {"sujet": "N1", "relation": "mother", "objet": "M1", "verdict": "non écrit", "titre": "N1"},
              {"sujet": "N2", "relation": "mother", "objet": "M2", "verdict": "non écrit", "titre": "N2"},
              {"sujet": "A1", "relation": "spouse", "objet": "E1", "verdict": "absent des paragraphes", "titre": ""}]
    return faits


def jugements_non_ecrit():
    return {"N1|mother|M1|N1": {"jugement": "oui"}, "N2|mother|M2|N2": {"jugement": "non"}}


def test_tirage_reproductible():
    faits = faits_du_banc()
    a = echantillon_dits.tirer(faits, "écrit juste", 3, graine=27)
    assert a == echantillon_dits.tirer(faits, "écrit juste", 3, graine=27)
    assert len(set(a)) == 3 and all(faits[i]["verdict"] == "écrit juste" for i in a)
    # moins de faits que demandé : tous, sans remise
    assert sorted(echantillon_dits.tirer(faits, "écrit faux", 5)) == [8, 9]


def test_score_symetrique():
    """Échantillon : 4 justes lus (3 dits dont 1 par chance, 1 non dit), 2 faux lus (1 dit, 1 non) → p_J = 3/4, q_J = 2/4, p_F = 1/2.
    J = 8, F = 2, NE_oui = 1 : dits = 8·0,75 + 2·0,5 + 1 = 8, juste ET dit = 8·0,5 = 4 → 50 % ; vraie précision 4 / 10."""
    echantillon = [{"verdict": "écrit juste", "dit": "oui", "origine": "lecture"},
                   {"verdict": "écrit juste", "dit": "oui", "origine": "lecture"},
                   {"verdict": "écrit juste", "dit": "oui", "origine": "chance"},
                   {"verdict": "écrit juste", "dit": "non", "origine": "chance"},
                   {"verdict": "écrit faux", "dit": "oui", "origine": "vraiment faux"},
                   {"verdict": "écrit faux", "dit": "non", "origine": "preuve fausse"}]
    s = echantillon_dits.score_symetrique(faits_du_banc(), jugements_non_ecrit(), echantillon, tirages=2000)
    assert s["brut"] == {"ecrit_juste": 8, "faits": 13, "taux": round(8 / 13, 4)}
    assert s["asymetrique"]["dits"] == 8 + 2 + 1                       # le §8.15 : tous les justes et tous les faux comptent dits
    d = s["dits"]
    assert d["dits_estimes"] == 8 and d["justes_et_dits_estimes"] == 4 and d["score"] == 0.5
    assert d["vraie_precision"] == 0.4 and d["justes_dits_lus"] == "3/4" and d["justes_dits_et_lus"] == "2/4"
    assert d["score_ic95"][0] < 0.5 < d["score_ic95"][1]
    texte = "\n".join(echantillon_dits.lisible(s))
    assert texte.index("BRUT") < texte.index("ASYMÉTRIQUE") < texte.index("SYMÉTRIQUE, dits")


def test_jugements_refuses(tmp_path):
    chemin = tmp_path / "j.tsv"
    ligne = ["ej-000", "écrit juste", "S", "director", "O", "S", "peut-être", "lecture", "", ""]
    chemin.write_text("\t".join(ligne) + "\n", encoding="utf-8")
    try:
        echantillon_dits.charger_jugements(chemin)
        assert False
    except ValueError:
        pass
    ligne[6], ligne[7] = "oui", "même valeur"                          # une origine de faux pour un juste : refusée
    chemin.write_text("\t".join(ligne) + "\n", encoding="utf-8")
    try:
        echantillon_dits.charger_jugements(chemin)
        assert False
    except ValueError:
        pass
    ligne[7] = "lecture"
    chemin.write_text("\t".join(ligne) + "\n", encoding="utf-8")
    assert echantillon_dits.charger_jugements(chemin)[0]["dit"] == "oui"


def test_wilson():
    bas, haut = echantillon_dits.wilson(270, 300)
    assert 0.86 < bas < 0.87 and 0.92 < haut < 0.94


def test_banc_brut_en_premier():
    rapport = {"base": "b", "questions": 1, "faits": 10, "verdicts": {"écrit juste": 8, "écrit faux": 1, "non écrit": 1, "absent des paragraphes": 0},
               "taux": {"écrit juste": 0.8, "écrit faux": 0.1, "non écrit": 0.1, "absent des paragraphes": 0.0},
               "stricts": {"juste et lu": 7, "juste ambigu": 1, "juste non lu": 0, "plusieurs valeurs": 1, "fausses en plus": 1},
               "taux_strict": 0.7, "par_relation": {}, "sous_causes_non_ecrit": {}, "exemples_causes": {}, "exemples": {},
               "ingestion_exacte": {"ecrit_juste": 8, "ecrit_faux": 1, "non_ecrit_oui": 0, "non_ecrit_partiel": 0, "non_ecrit_non": 1,
                                    "non_juge": 0, "absent": 0, "dits": 9, "dits_avec_partiels": 9, "score_dits": 0.8889,
                                    "score_avec_partiels": 0.8889, "par_relation": {}}}
    lignes = lisible(rapport).splitlines()
    assert lignes[1] == "BRUT (le premier chiffre) : écrit juste 8 / 10 faits de preuve = 80.0%"
    assert lignes[2].startswith("STRICT : juste et lu 7 / 10")
    assert lignes[3].startswith("RAPPORTÉ AUX FAITS DITS, asymétrique") and "8 / 9 = 88.9%" in lignes[3]


def test_journal_brut_et_cause(tmp_path):
    base_a, base_b = tmp_path / "a.rkyv", tmp_path / "b.rkyv"
    base_a.write_bytes(b"base a")
    base_b.write_bytes(b"base b")
    banc = tmp_path / "banc.json"

    def rapport(base):
        banc.write_text(json.dumps({"base": str(base), "faits": 31120, "verdicts": {"écrit juste": 28559}, "taux": {"écrit juste": 0.9177},
                                    "stricts": {"juste et lu": 26966}, "taux_strict": 0.8665,
                                    "ingestion_exacte": {"score_dits": 0.968, "dits": 29502, "score_avec_partiels": 0.959,
                                                         "dits_avec_partiels": 29778, "non_juge": 133},
                                    "par_relation": {}}), encoding="utf-8")
        return banc
    journal = tmp_path / "journal.jsonl"
    l1 = tableau.ligne_du_jour("x", banc=rapport(base_a), journal=journal)
    assert l1["cause"] == "première" and l1["banc"]["ecrit_juste_n"] == 28559 and l1["banc"]["ingestion_dits_denominateur"] == 29502
    tableau.ajouter_ligne(l1, journal)
    l2 = tableau.ligne_du_jour("x", banc=rapport(base_b), journal=journal)         # même code de banc, autre base
    assert l2["cause"] == "base"
    tableau.ajouter_ligne(l2, journal)
    l3 = dict(tableau.ligne_du_jour("x", banc=rapport(base_b), journal=journal))
    assert l3["cause"] == "identique"
    l3["empreintes"] = {**l3["empreintes"], "banc": "autre"}                       # même base, banc corrigé
    assert tableau.cause_du_changement(l3, l2) == "banc"
    l3["empreintes"]["base"] = "autre"
    assert tableau.cause_du_changement(l3, l2) == "mêlé"
    assert tableau.cause_du_changement({"empreintes": {}}, l2) == "inconnue"
    l3["cause"] = tableau.cause_du_changement(l3, l2)
    tableau.ajouter_ligne(l3, journal)
    table = tableau.afficher(journal).splitlines()
    entete = table[0]
    assert entete.index("cause") < entete.index("brut") < entete.index("lu✓") < entete.index("ingé.asym") < entete.index("couv.")
    assert "28559/31120 91.8%" in table[2] and "96.8%/29502" in table[2] and "première" in table[2]
    assert "base" in table[3] and "mêlé" in table[4]


def test_causes_du_journal_passe(tmp_path):
    journal = tmp_path / "journal.jsonl"
    journal.write_text(json.dumps({"date": "2026-10-26T18:57", "commit": "0dee32a", "base": "2wiki-contextes.homonymes",
                                   "banc": {"ecrit_juste": 0.9049, "faits": 31120, "juste_et_lu": 0.8449}}) + "\n", encoding="utf-8")
    assert tableau.completer_journal(journal) == 1
    ligne = json.loads(journal.read_text(encoding="utf-8"))
    assert ligne["cause"] == "mêlé" and "+887" in ligne["decomposition"]
    assert "28160/31120 90.5%" in tableau.afficher(journal)     # 0,9049 × 31 120, arrondi
    # un rapport du banc réécrit depuis (même chemin, autre base) ne complète pas la ligne
    rapport = tmp_path / "banc.json"
    rapport.write_text(json.dumps({"faits": 31120, "verdicts": {"écrit juste": 22770}, "taux": {"écrit juste": 0.7317}}), encoding="utf-8")
    journal.write_text(json.dumps({"date": "2026-10-26T00:58", "commit": "cb3b2b8", "base": "2wiki-contextes", "rapports": {"banc": str(rapport)},
                                   "banc": {"ecrit_juste": 0.7234, "faits": 31120}}) + "\n", encoding="utf-8")
    tableau.completer_journal(journal)
    assert "ecrit_juste_n" not in json.loads(journal.read_text(encoding="utf-8"))["banc"]
    assert "22512/31120 72.3%" in tableau.afficher(journal)


def ecrire_part(dossier, partage, lignes_paragraphes, lignes_faits):
    (dossier / partage).mkdir(parents=True)
    with gzip.open(dossier / partage / "paragraphes-part0000.jsonl.gz", "wt", encoding="utf-8") as f:
        for x in lignes_paragraphes:
            f.write(json.dumps(x) + "\n")
    with gzip.open(dossier / partage / "faits-part0000.jsonl.gz", "wt", encoding="utf-8") as f:
        for x in lignes_faits:
            f.write(json.dumps(x) + "\n")


def test_corrige_v2_sans_filtre(tmp_path):
    from ingestion.entrainer_lecteur_paragraphe import corrige_v2
    paragraphe = {"titre": "Ajax the Lesser", "paragraphe": 0, "texte": "Ajax was the son of Oileus. He fought in the Trojan War.",
                  "faits": [[0, "father", 1, False, False, "Ajax the Lesser", "Oileus", "P22", True],
                            [0, "participated in conflict", 2, True, False, "Ajax the Lesser", "Trojan War", "P607", False]]}
    seul_retire = {"titre": "B", "paragraphe": 0, "texte": "B is in C.", "faits": [[0, "country", 1, False, False, "B", "C", "P17", False]]}
    ecrire_part(tmp_path, "test", [paragraphe, seul_retire], [])
    parts = sorted((tmp_path / "test").glob("paragraphes-part*.jsonl.gz"))
    filtre = corrige_v2("test", parts)
    brut = corrige_v2("test", parts, filtre=False)
    assert len(filtre) == 1 and [f[1] for f in filtre[0]["faits"]] == ["father"]
    assert len(brut) == 2 and [f[1] for f in brut[0]["faits"]] == ["father", "participated in conflict"]


def test_faits_retires_par_le_filtre(tmp_path):
    from mesures.echantillon_filtre_v2 import faits_retires, paragraphes
    faits = [{"titre": "A", "paragraphe": 0, "phrase": "A was born in B.", "relation": "place of birth", "objet": {"libelle": "B"},
              "garde_par_filtre": True},
             {"titre": "A", "paragraphe": 1, "phrase": "He lived in C.", "relation": "place of death", "objet": {"libelle": "C"},
              "garde_par_filtre": False},
             {"titre": "A", "paragraphe": 1, "phrase": "He lived in C.", "relation": "taxon common name", "objet": {"libelle": "C"},
              "garde_par_filtre": False}]
    ecrire_part(tmp_path, "test", [{"titre": "A", "paragraphe": 1, "texte": "He lived in C."}], faits)
    retires = faits_retires("test", tmp_path)
    assert [x["relation"] for x in retires] == ["place of death"]               # gardé exclu, relation hors des 100 exclue
    assert paragraphes({("A", 1)}, "test", tmp_path) == {("A", 1): "He lived in C."}
