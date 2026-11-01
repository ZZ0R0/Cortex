"""Le témoin : partage (graine, strates), forme des entrées et sorties, lots, réseau, génération déterministe, juge d'un fichier."""

import pytest

from temoin.editions import appliquer
from temoin.mesurer import juger_fichier
from temoin.partage import partager_commits, partager_depots


def test_partage_des_commits_strates_et_graine():
    commits = [{"sha": f"{i:040x}", "parent": "0" * 40, "message": f"m{i}", "tests": [{"x": 1}] if i < 84 else [],
                "fichiers_py": [{"statut": "M", "chemin": f"poc/f{i}.py"}]} for i in range(100)]
    p1, p2 = partager_commits(commits), partager_commits(list(reversed(commits)))
    assert p1 == p2                                   # l'ordre du fichier ne compte pas
    assert len(p1["dev"]) == len(p1["test"]) == 50
    assert sum(c["avec_tests"] for c in p1["dev"]) == 42 == sum(c["avec_tests"] for c in p1["test"])
    assert not {c["sha"] for c in p1["dev"]} & {c["sha"] for c in p1["test"]}
    assert partager_commits(commits, 1) != p1


def test_partage_des_depots():
    parts = partager_depots([f"d{i}" for i in range(1000)] * 2)
    assert sum(v == "test" for v in parts.values()) == 50 and sum(v == "dev" for v in parts.values()) == 20


def test_juge_d_un_fichier():
    avant = "def f():\n    return 1\n\n\ndef g():\n    return 2\n"
    apres = avant.replace("return 2", "return 3")
    juste = juger_fichier({"avant": avant, "apres": apres}, apres.replace("def g", "# commentaire\ndef g"))
    assert juste["arbre identique"] and not juste["texte identique"] and juste["bonne fonction"]
    ailleurs = juger_fichier({"avant": avant, "apres": apres}, avant.replace("return 1", "return 0"))
    assert ailleurs["faible"] and not ailleurs["bonne fonction"] and not ailleurs["arbre identique"]
    casse = juger_fichier({"avant": avant, "apres": apres}, avant.replace("return 2", "return ("))
    assert not casse["compile"] and casse["changé"] and not casse["faible"]
    rien = juger_fichier({"avant": avant, "apres": apres}, avant)
    assert not rien["changé"] and rien["compile"] and rien["unités touchées"] == 0


def test_entree_sortie_et_relecture():
    from temoin.jeu import CHEMIN_TOKENISEUR, charger_tokeniseur, entree, ids_speciaux, lire_sortie, sortie
    if not CHEMIN_TOKENISEUR.exists():
        pytest.skip("tokeniseur du témoin absent (data/jeux/temoin/)")
    tok = charger_tokeniseur()
    editions = [("    scripts=['bin/a'],\n", "    scripts=['bin/a', 'bin/b'],\n"), ("x = 1\n", "")]
    ids = sortie(tok, editions)
    assert lire_sortie(tok, ids) == (editions, True)
    assert lire_sortie(tok, ids[:-1])[1] is False                       # sans <fin> : mal formée
    assert lire_sortie(tok, sortie(tok, [])) == ([], True)
    e = entree(tok, "setup.py", "Add b", tok.encode("x = 1\n").ids)
    s = ids_speciaux(tok)
    assert e[0] == s["<chemin>"] and e[-1] == s["<edit>"] and s["<code>"] in e


def test_lots_par_longueur():
    import numpy as np
    from temoin.entrainer import lots_par_longueur
    exemples = [(np.zeros(n, dtype=np.int64), 1) for n in (10, 300, 12, 290)]
    assert lots_par_longueur(exemples, 600) == [[0, 2], [3, 1]]


def test_generation_deterministe_et_appliquee(tmp_path):
    torch = pytest.importorskip("torch")
    from temoin.jeu import CHEMIN_TOKENISEUR, TAILLE_VOCABULAIRE
    if not CHEMIN_TOKENISEUR.exists():
        pytest.skip("tokeniseur du témoin absent (data/jeux/temoin/)")
    from temoin.generer import Generateur, produire
    from temoin.reseau import construire
    torch.manual_seed(0)
    reseau = construire("04m", TAILLE_VOCABULAIRE)
    chemin = tmp_path / "temoin-essai.pt"
    torch.save({"etat": reseau.state_dict(), "config": reseau.config, "taille": "04m"}, chemin)
    g = Generateur(chemin, appareil="cpu", lot=4)
    fichiers = [{"chemin": "a.py", "message": "Fix it", "avant": "x = 1\ny = 2\n" * k} for k in (1, 3, 40)]
    p1, p2 = produire(g, fichiers), produire(g, fichiers)
    assert [p.texte for p in p1] == [p.texte for p in p2] and [p.editions for p in p1] == [p.editions for p in p2]
    for f, p in zip(fichiers, p1):
        assert p.texte == appliquer(f["avant"], _morceaux(g, f), p.editions)[0]


def _morceaux(g, f):
    from temoin.jeu import morceaux_du_fichier
    return morceaux_du_fichier(g.tok, f["avant"])[0]
