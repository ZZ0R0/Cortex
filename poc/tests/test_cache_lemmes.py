"""Vérifie le cache des lemmes de `mesures/couverture.py` (`CacheLemmes`) : mêmes jetons par lots que un à un, relu du disque, ligne coupée
ignorée."""
from __future__ import annotations

from cortex.analyse import analyseur
from mesures.couverture import CacheLemmes, texte_pour_lemmes

NOMS = ["The Uninvited Guest", "Crimen a las tres", "Monster a Go Go", "About a Wife, a Dream and Another...", "Xawery Żuławski",
        texte_pour_lemmes("Weston-super-Mare (town)")]


def test_lots_egaux_a_l_appel_isole(tmp_path):
    nlp = analyseur()
    isoles = CacheLemmes(nlp, tmp_path / "a")
    attendus = [isoles.jetons_de(t) for t in NOMS]          # un par un : le chemin d'avant (nlp(texte))
    lots = CacheLemmes(nlp, tmp_path / "b")
    assert lots.prechauffer(NOMS) == len(NOMS)
    assert [lots.jetons[t] for t in NOMS] == attendus
    assert lots.prechauffer(NOMS) == 0                       # déjà là : rien à refaire
    assert attendus[1][1] == ("a", "PRON", False)            # « a » PRON avec l'analyseur syntaxique (DET sans : il reste actif)


def test_relu_du_disque_et_ligne_coupee(tmp_path):
    nlp = analyseur()
    premier = CacheLemmes(nlp, tmp_path)
    premier.prechauffer(NOMS[:2])
    with open(premier.chemin, "ab") as f:
        f.write(b'["coupe", [["coupe", "NOUN"')               # un processus tué en pleine écriture : pas de fin de ligne
    second = CacheLemmes(nlp, tmp_path)
    assert second.jetons_de(NOMS[0]) == premier.jetons[NOMS[0]]
    assert second.appels_spacy == 0                          # lu sur le disque, spaCy n'a pas tourné
    assert "coupe" not in second.jetons
    assert texte_pour_lemmes("Fame (1936 film)") == "Fame"


def test_empreinte_sans_charger_le_modele(tmp_path):
    """L'empreinte lue dans le paquet installé (sans charger spaCy) est celle du modèle chargé : le même fichier de cache ; le modèle ne se
    charge qu'au premier texte absent."""
    from mesures.couverture import identite_du_modele, meta_du_modele
    nlp = analyseur()
    assert identite_du_modele(*meta_du_modele()) == identite_du_modele(nlp.meta, list(nlp.pipe_names))
    appels = []
    paresseux = CacheLemmes(lambda: appels.append(1) or nlp, tmp_path)
    assert paresseux.chemin == CacheLemmes(nlp, tmp_path).chemin
    paresseux.jetons["Dogs bark"] = (("dog", "NOUN", False), ("bark", "VERB", False))
    paresseux.lu = True
    assert paresseux.jetons_de("Dogs bark")[0][0] == "dog" and appels == []      # dans le cache : pas de modèle
    paresseux.jetons_de("Cats eat fish")
    assert appels == [1]
