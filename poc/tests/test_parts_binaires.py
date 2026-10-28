"""Vérifie `cortex/parts_binaires.py` : la part binaire redonne les mêmes documents que la part texte, en entier et par tranches ; elle
n'est lue que si elle vient de la part texte telle qu'elle est ; la part texte n'est jamais touchée."""
from __future__ import annotations

import os

from cortex.analyse import ecrire_analyse, lire_analyse, lire_analyse_texte
from cortex.parts_binaires import chemin_binaire, chemin_binaire_valide, convertir_part, lire_binaire, verifier_part

TEXTES = ["The United States Army built the dam.", "Cats do not eat vegetables.", "Xawery Żuławski (born 22 December 1971 in Warsaw) "
          "is a Polish film director.", "He is the son of actress Małgorzata Braunek.", "Destinies were tangled.", "A b|c d."]


def test_meme_documents_entiers_et_par_tranches(tmp_path):
    part = tmp_path / "part0000.gz"
    assert ecrire_analyse(TEXTES, part) == len(TEXTES)
    octets_texte = part.read_bytes()
    rapport = convertir_part(part, documents_par_bloc=4)               # deux blocs : 4 + 2 documents
    assert rapport["documents"] == len(TEXTES) and chemin_binaire(part).exists()
    assert part.read_bytes() == octets_texte                              # la part texte n'est pas touchée
    texte = list(lire_analyse_texte(part))
    assert list(lire_binaire(chemin_binaire(part))) == texte
    assert verifier_part(part) == {"documents": len(TEXTES), "differents": 0}
    for debut, fin in ((0, 1), (1, 5), (3, 4), (4, None), (5, 6), (6, None)):
        assert list(lire_binaire(chemin_binaire(part), debut, fin)) == texte[debut:fin]
    assert chemin_binaire_valide(part) == chemin_binaire(part)
    assert list(lire_analyse(part)) == texte                              # lue par la forme binaire, les mêmes `Mot`
    assert any(m.forme != m.base for doc in texte for m in doc)           # la forme écrite (« Destinies ») est gardée


def test_binaire_ignoree_si_la_part_texte_change(tmp_path, monkeypatch):
    part = tmp_path / "part0000.gz"
    ecrire_analyse(TEXTES[:2], part)
    convertir_part(part)
    os.utime(part, ns=(1, 1))                                              # une autre date : la binaire ne vient plus de cette part
    assert chemin_binaire_valide(part) is None
    convertir_part(part)
    assert chemin_binaire_valide(part) is not None
    monkeypatch.setenv("CORTEX_SANS_BINAIRE", "1")
    assert chemin_binaire_valide(part) is None
