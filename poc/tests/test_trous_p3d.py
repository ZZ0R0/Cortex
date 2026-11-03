"""Tests du supplément de P3-d (`trous.generer --rang-min 7 --train-seulement`, `pilote/code_trous_volume.py`).

1. Le supplément continue le tirage de P3 sans le refaire : sur un vrai fichier de la bibliothèque standard (`json/decoder.py`), les trous
   de rang > 7 écrits avec `RANG_MIN = 7` sont exactement les trous de rang 8+ du tirage complet (même nœud, même texte, même cible), et
   deux exécutions donnent les mêmes octets (déterminisme).
2. Aucune fuite, sur le supplément écrit (`poc/data/trous/rangs-8-plus/`) : tout trou est du côté train, d'un fichier autorisé (ni talon,
   ni CommitPackFT de dev ou de test, ni autre version d'un tel fichier, ni Cortex : la base n'est pas une source) ; aucun fichier n'a le
   texte d'un fichier de dev ou de test du jeu de P3 ; aucune fonction n'a le texte d'une fonction de dev ou de test ; tous les rangs ≥ 8.
3. L'ordre du tirage de P3-d (`tirage_supplement`) : déterministe, rangs croissants dans chaque sorte, les 100 000 premiers trous à la
   répartition des sortes du train de P3 (à 1 point près).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from connaissance.sources import BASES  # noqa: E402
from trous import generer  # noqa: E402
from trous.generer import BASES_SOURCES  # noqa: E402

BASES_PRESENTES = all((BASES / f"code-{b}.rkyv").exists() for b in BASES_SOURCES)
JEU_P3 = generer.RACINE_POC / "data" / "jeux" / "trous"
SUPPLEMENT_ECRIT = (generer.SUPPLEMENT_P3D / "index.npy").exists() and (JEU_P3 / "index.npy").exists()


@pytest.fixture(scope="module")
def contexte():
    if not BASES_PRESENTES:
        pytest.skip("bases code-*.rkyv absentes")
    from connaissance.recherche import Corpus
    generer.PREP = generer.preparer(Corpus(["stdlib", "tiers", "commitpackft"]), journal=lambda s: None)
    generer.initialiser()
    return generer.CTX


def test_le_supplement_continue_le_tirage_de_p3(contexte):
    fi = next(i for i, f in enumerate(contexte.corpus.par_nom["stdlib"].fichiers) if f["chemin"] == "stdlib/json/decoder.py")
    k_avant, rang_avant = generer.K_TROUS, generer.RANG_MIN
    try:
        generer.K_TROUS, generer.RANG_MIN = 30, 0
        complet = generer.traiter_fichier(("stdlib", fi))
        generer.RANG_MIN = 7
        a = generer.traiter_fichier(("stdlib", fi))
        b = generer.traiter_fichier(("stdlib", fi))
        generer.K_TROUS, generer.RANG_MIN = generer.TROUS_MAX, 0
        jeu_p3 = generer.traiter_fichier(("stdlib", fi))
    finally:
        generer.K_TROUS, generer.RANG_MIN = k_avant, rang_avant
    assert a["échec"] is None and a["trous"]
    assert all(t["rang"] > 7 for t in a["trous"])
    # déterministe, octet pour octet
    dump = lambda r: [json.dumps(t, ensure_ascii=False, sort_keys=True) for t in r["trous"]]  # noqa: E731
    assert dump(a) == dump(b)
    # les rangs 8+ du tirage complet, et rien d'autre
    assert dump(a) == [json.dumps(t, ensure_ascii=False, sort_keys=True) for t in complet["trous"] if t["rang"] > 7]
    # les rangs 1 à 7 du tirage complet sont ceux du jeu de P3 (k = 7) : le supplément ne réécrit aucun trou existant
    p3 = {(t["fonction"]["empreinte"], t["rang"]): t["id"] for t in jeu_p3["trous"]}
    assert {(t["fonction"]["empreinte"], t["rang"]): t["id"] for t in complet["trous"] if t["rang"] <= 7} == p3
    assert not ({t["id"] for t in a["trous"]} & set(p3.values()))


@pytest.mark.skipif(not SUPPLEMENT_ECRIT, reason="supplément de P3-d non écrit")
def test_supplement_sans_fuite():
    x = np.load(generer.SUPPLEMENT_P3D / "index.npy")
    p3 = np.load(JEU_P3 / "index.npy")
    prep = np.load(generer.PREPARATION)
    manifeste = json.loads((generer.SUPPLEMENT_P3D / "manifeste.json").read_text(encoding="utf-8"))
    assert manifeste["bases_sources"] == list(BASES_SOURCES)          # ni Cortex ni une autre base
    assert len(x) > 0 and (x["cote"] == 0).all() and (x["rang"] >= 8).all()
    for k, base in enumerate(BASES_SOURCES):
        m = x["base"] == k
        if not m.any():
            continue
        fich = x["fichier"][m].astype(np.int64)
        assert prep[f"{base}|autorise"][fich].all()                       # aucun talon, aucun CommitPackFT hors train
        assert (prep[f"{base}|cote"][fich] == 0).all()                    # côté train du partage de P3
    # aucun fichier n'a le texte d'un fichier de dev ou de test du jeu de P3
    def empreintes(index, cotes):
        sortie = set()
        for k, base in enumerate(BASES_SOURCES):
            m = (index["base"] == k) & np.isin(index["cote"], cotes)
            sortie |= set(prep[f"{base}|empreinte"][index["fichier"][m].astype(np.int64)].tolist())
        return sortie
    assert not (empreintes(x, [0]) & empreintes(p3, [1, 2]))
    # aucune fonction n'a le texte d'une fonction de dev ou de test
    assert not (set(x["fonction"].tolist()) & set(p3["fonction"][p3["cote"] > 0].tolist()))
    # les fonctions du supplément sont des fonctions du train de P3 (mêmes fonctions, autres trous)
    assert set(x["fonction"].tolist()) <= set(p3["fonction"][p3["cote"] == 0].tolist())


@pytest.mark.skipif(not SUPPLEMENT_ECRIT, reason="supplément de P3-d non écrit")
def test_tirage_supplement_deterministe_par_rang_et_au_prorata_des_sortes():
    from pilote.code_trous_volume import parts_cibles, tirage_supplement
    a, b = tirage_supplement(), tirage_supplement()
    assert np.array_equal(a, b) and len(np.unique(a)) == len(a)
    x = np.load(generer.SUPPLEMENT_P3D / "index.npy")
    assert len(a) == len(x)
    rangs, sortes = x["rang"][a].astype(np.int64), x["sorte"][a]
    for s in range(7):                                  # dans une sorte, les rangs ne décroissent pas
        assert (np.diff(rangs[sortes == s]) >= 0).all()
    premiers = np.bincount(sortes[:100_000], minlength=7) / 100_000
    assert np.abs(premiers - parts_cibles()).max() < 0.01
