"""Tests de C4 (PLAN-CODE-CONTRAINTES) : les démonstrations (référence décomposée en choix), le réseau du marcheur, la recherche en
faisceau, le témoin texte."""

from __future__ import annotations

from pathlib import Path

import pytest

DONNEES = Path(__file__).resolve().parent.parent / "data" / "connaissance"
PRETS = (DONNEES / "c2c3" / "gabarits.pkl").exists() and (DONNEES / "c2c3" / "taches-mbpp-full.jsonl").exists()

TACHE = {"id": "essai/12", "jeu": "essai", "cote": "test", "entree": "sort_matrix", "parametres": ["M"],
         "enonce": "Write a function to sort a given matrix in ascending order according to the sum of its rows.",
         "litteraux": [], "types_parametres": [["list"]], "types_elements": [["list"]], "setup": "",
         "tests": ["assert sort_matrix([[1, 2, 3], [2, 4, 5], [1, 1, 1]])==[[1, 1, 1], [1, 2, 3], [2, 4, 5]]"],
         "code": "def sort_matrix(M):\n    result = sorted(M, key=sum)\n    for row in result:\n        row[0] += 0\n    return result\n"}


@pytest.fixture(scope="module")
def environnement():
    from code_sachable.demonstrations import Environnement, tuteurs_principaux
    return Environnement(tuteurs_principaux())


@pytest.mark.skipif(not PRETS, reason="comptes et tâches non préparés")
def test_marcheur_code_decomposition_rejoue_la_reference(environnement):
    """La référence `result = sorted(M, key=sum)` / `for row in result: row[0] += 0` / `return result` se décompose en choix des listes
    des tuteurs ; le programme rejoué est la référence aux noms neufs près (`result` → v1, `row` → v2) ; chaque cible est dans sa liste ;
    l'affectation augmentée sur un accès indicé passe par un trou d'expression."""
    from code_sachable.demonstrations import decomposer
    d = decomposer(environnement, TACHE)
    assert d["ok"], d["raison"]
    assert d["programme"] == ("def sort_matrix(M):\n    v1 = sorted(M, key=sum)\n    for v2 in v1:\n        v2[0] += 0\n"
                              "    return v1\n")
    sortes = [p["sorte"] for p in d["pas"]]
    assert sortes[0] == "instr" and "kw" in sortes and "cible" in sortes and "op" in sortes
    for p in d["pas"]:
        assert 0 <= p["cible"] < len(p["options"])
        assert "⟨?⟩" in p["texte"]
    kw = next(p for p in d["pas"] if p["sorte"] == "kw")
    assert kw["options"][kw["cible"]][0] == "key"


def test_marcheur_code_appariement_et_rendu():
    """L'appariement lie un trou d'expression au sous-arbre de la référence, une variable neuve à un nom, et refuse un nom neuf
    apparié à un paramètre ; une tranche et un argument étoilé ne sont pas mis entre parenthèses."""
    import ast
    from code_sachable.demonstrations import Appariement, _tranche, etage_du_marcheur
    ref = ast.parse("res = [x + 1 for x in xs]\nreturn res").body
    app = Appariement({"xs"})
    partiel = ast.parse("v1 = __h3__\n__b9__").body
    assert app.bloc(partiel, ref)
    assert ast.unparse(app.liaisons[3]) == "[x + 1 for x in xs]" and len(app.liaisons[9]) == 1
    assert app.frais == {"v1": "res"}
    assert not Appariement({"xs"}).bloc(ast.parse("v1 = 0\nreturn v1").body, ast.parse("xs = 0\nreturn xs").body)
    assert etage_du_marcheur(app.liaisons[3]) == "ListComp(elt=?,generators=comprehension(target=?,iter=?))"
    assert etage_du_marcheur(ast.parse("sorted(M, key=sum)").body[0].value) == "Call(func=?,args=?,keywords=keyword(value=?))"
    assert _tranche("1:") and _tranche("a:b:2") and not _tranche("lambda a1: a1") and not _tranche("{a: b}")


@pytest.mark.skipif(not PRETS, reason="comptes et tâches non préparés")
def test_marcheur_code_reseau_et_faisceau(environnement):
    """Le réseau (non entraîné, petit) rend des logits sur les options d'un pas ; le faisceau B = 2 rend des programmes complets
    distincts, triés par log-probabilité ; le tuteur seul (sans réseau) aussi."""
    import torch
    from code_sachable.marcheur import Marcheur, Politique, Specification, assembler, encoder_pas, faisceau
    torch.manual_seed(0)
    r = Marcheur(d=32, couches=1, tetes=2)
    spec = Specification(TACHE)
    e = environnement.commencer(TACHE)
    t = e.pile[0]
    pas = encoder_pas(spec, t.sorte, t.place, environnement.rendre_partiel(e, marques=True), [[v, lp] for v, lp, _ in e.options])
    logits = r(assembler([pas, pas], torch.device("cpu")))
    assert logits.shape == (2, len(e.options)) and torch.isfinite(logits).all()
    for reseau in (r, None):
        progs = faisceau(environnement, TACHE, Politique(reseau, torch.device("cpu")), 2, pas_max=60, finis_max=3)
        assert progs and len({p for _, p, _ in progs}) == len(progs)
        assert all(a[0] >= b[0] for a, b in zip(progs, progs[1:]))
        assert progs[0][1].startswith("def sort_matrix(M):")


@pytest.mark.skipif(not (Path(__file__).resolve().parent.parent / "data" / "jeux" / "temoin" / "tokeniseur.json").exists(),
                    reason="tokeniseur du témoin absent")
def test_marcheur_code_temoin_texte_exemple_et_faisceau(tmp_path, monkeypatch):
    """Le témoin texte lit `<msg> énoncé <chemin> tests <code> def …:⏎` et écrit le corps (imports du module en tête) jusqu'à `<fin>` ;
    la perte ne porte que sur ce qu'il écrit ; le faisceau d'un petit réseau non entraîné rend des programmes commençant par la ligne
    `def`."""
    import torch
    from code_sachable import temoin_texte as tt
    from temoin.reseau import Temoin
    t = dict(TACHE, code="import re\ndef sort_matrix(M):\n    '''doc'''\n    return sorted(M, key=sum)\n")
    assert tt.texte_cible(t) == "def sort_matrix(M):\n    import re\n    return sorted(M, key=sum)\n"
    C = tt.Codeur()
    ids, n = C.exemple(t)
    assert ids[n - 1] != C.s["<fin>"] and ids[-1] == C.s["<fin>"]
    assert C.tok.decode(ids[n:-1]).startswith("    import re")
    torch.manual_seed(0)
    r = Temoin(C.tok.get_vocab_size(), d=32, couches=1, tetes=2, cachee=64)
    l = tt.perte(r, *next(tt.lots([(ids, n)], 1, torch.device("cpu"))))
    assert torch.isfinite(l)
    monkeypatch.setattr(tt, "MODELES", tmp_path)
    torch.save({"config": r.config, "etat": r.state_dict()}, tmp_path / "petit.pt")
    E = tt.Ecrivain("petit", torch.device("cpu"))
    progs = E.faisceau(t, 2, pas_max=8)
    assert all(p.startswith("def sort_matrix(M):") for _, p in progs)
