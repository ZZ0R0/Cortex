"""Le témoin texte sur les tâches fabriquées du plan 3 (`temoin/taches.py`, `temoin/mesurer_taches.py`) : le gabarit de la demande, les
éditions de référence exactes sur des tâches réelles, le juge du pilote sur « ne rien changer »."""

import pytest

from temoin.editions import appliquer, editions_de_reference
from temoin.taches import CHEMIN_TACHES, CHEMIN_TOKENISEUR, demande


def test_gabarit_de_la_demande():
    tache = {"famille": "paramètre", "fichier": "poc/code_python/convention.py", "fonction": "valeur_en_texte",
             "but": {"sorte": "ajouter_paramètre", "cible": 19804, "nom": "strict", "valeur": "False"}}
    assert demande(tache) == ("Add keyword-only parameter `strict` (no default) to `valeur_en_texte` and pass `strict=False` at every "
                              "call. Defined in poc/code_python/convention.py.")
    renommage = {"famille": "renommage", "fichier": "poc/cortex/marche.py", "fonction": "entree", "portée": "locale",
                 "but": {"sorte": "renommer_symbole", "ancien": "actifs", "nouveau": "actifs_r"}}
    assert demande(renommage) == "Rename local variable `actifs` to `actifs_r` in function `entree` (poc/cortex/marche.py)."
    faute = {"famille": "faute", "but": {"sorte": "corriger_test", "nom": "tests/test_x.py::test_y"}}
    assert "tests/test_x.py::test_y" in demande(faute)
    with pytest.raises(ValueError):
        demande({"famille": "commit", "but": {}})


def _taches(n_par_famille: int = 1) -> list[dict]:
    if not CHEMIN_TACHES.exists():
        pytest.skip("data/jeux/temoin-taches/taches.jsonl.gz absent (temoin.taches extraire)")
    from temoin.taches import lire_taches
    vues, sortie = {}, []
    for t in lire_taches(splits={"dev"}):
        if t["origine"] == "jeu" and vues.get(t["famille"], 0) < n_par_famille:
            vues[t["famille"]] = vues.get(t["famille"], 0) + 1
            sortie.append(t)
    return sortie


def test_editions_de_reference_exactes_sur_trois_taches():
    if not CHEMIN_TOKENISEUR.exists():
        pytest.skip("tokeniseur des tâches absent (temoin.taches jeu)")
    from temoin.taches import charger_tokeniseur, morceaux_du_fichier
    tok = charger_tokeniseur()
    taches = [t for t in _taches() if t["famille"] in ("paramètre", "renommage", "remplacement")]
    assert len(taches) == 3
    for t in taches:
        changes = 0
        for f in t["fichiers"]:
            morceaux, _ = morceaux_du_fichier(tok, f["avant"])
            ref = editions_de_reference(f["avant"], f["après"], morceaux)
            assert ref.exacte, (t["id"], f["chemin"])
            assert appliquer(f["avant"], morceaux, ref.par_morceau)[0] == f["après"]
            changes += f["avant"] != f["après"]
        assert changes >= 1, t["id"]


def test_juge_ne_rien_changer():
    """« Ne rien changer » : une tâche paramètre échoue au contrôle (aucun appel ne passe `strict=False`) ; une tâche nom mort dont le
    nom est vivant réussit (garder est la décision juste) ; le texte d'après posé réussit le contrôle. pytest n'est pas lancé ici."""
    from temoin.mesurer_taches import installer_le_gel, juger
    controles = installer_le_gel()
    taches = {t["famille"]: t for t in _taches()}
    t = taches["paramètre"]
    rien = juger(controles, t, {f["chemin"]: f["avant"] for f in t["fichiers"]}, avec_pytest=False)
    assert not rien["réussie"] and not rien["contrôle"] and not rien["changé"] and rien["compile"]
    reference = juger(controles, t, {f["chemin"]: f["après"] for f in t["fichiers"]}, avec_pytest=False)
    assert reference["contrôle"] and reference["arbre identique"] and reference["réussie"]
    vivants = [x for x in _taches(12) if x["famille"] == "nom_mort" and x["vérité"] != "mort"]
    if vivants:
        v = vivants[0]
        garde = juger(controles, v, {f["chemin"]: f["avant"] for f in v["fichiers"]}, avec_pytest=False)
        assert garde["réussie"] and garde["issue"]["décision juste"]
