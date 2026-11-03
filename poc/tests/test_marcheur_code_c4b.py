"""Tests de C4 suite (PLAN-CODE-CONTRAINTES) : un test par levier — le tuteur de l'énoncé (levier 1), la recherche meilleur d'abord avec
le score du réseau (levier 2), le trait « déjà écrit » restreint aux variables locales (levier 3)."""

from __future__ import annotations

import math
from pathlib import Path

import pytest

DONNEES = Path(__file__).resolve().parent.parent / "data" / "connaissance"
PRETS = (DONNEES / "c2c3" / "gabarits.pkl").exists() and (DONNEES / "c2c3" / "taches-mbpp-full.jsonl").exists()

TACHE = {"id": "essai/12", "jeu": "essai", "cote": "test", "entree": "sort_matrix", "parametres": ["M"],
         "enonce": "Write a function to sort a given matrix in ascending order according to the sum of its rows.",
         "litteraux": [], "types_parametres": [["list"]], "types_elements": [["list"]], "setup": "",
         "tests": ["assert sort_matrix([[1, 2, 3], [2, 4, 5], [1, 1, 1]])==[[1, 1, 1], [1, 2, 3], [2, 4, 5]]",
                   "assert sort_matrix([[1, 2, 3], [-2, 4, -5], [1, -1, 1]])==[[-2, 4, -5], [1, -1, 1], [1, 2, 3]]",
                   "assert sort_matrix([[5,8,9],[6,4,3],[2,1,4]])==[[2, 1, 4], [6, 4, 3], [5, 8, 9]]"],
         "code": "def sort_matrix(M):\n    result = sorted(M, key=sum)\n    return result\n"}


@pytest.mark.skipif(not PRETS, reason="comptes et tâches non préparés")
def test_marcheur_code_enonce_releve_les_options_annoncees():
    """Levier 1. Les mots (« sorted », « sorting » → sort), les événements d'un corps, le relèvement : sur trois documents où « sort »
    vient avec `sorted` et deux où « count » vient avec `.count`, `n:sorted` est relevé pour un énoncé qui dit « sort » et abaissé
    pour un énoncé qui dit « count » ; un document retiré (`exclure`) compte exactement comme s'il n'avait jamais été ajouté ; le
    tuteur de l'énoncé fait monter `sorted` à `Call.func` pour MBPP 12 (mêmes options, autre ordre) par rapport à β = 0."""
    from code_sachable.enonce import Association, TuteursEnonce, evenements, mots_de_l_enonce, raciner
    from code_sachable.listes import Portee, Variable
    assert raciner("sorting") == raciner("sorted") == raciner("sorts") == "sort"
    assert raciner("reverse") == raciner("reversed")
    assert {"sort", "matrix", "sum", "row"} <= mots_de_l_enonce(TACHE["enonce"], "sort_matrix")
    ev = evenements(TACHE["code"])
    assert {"n:sorted", "n:sum", "k:key", "i:affectation{cible:nom,valeur:appel}", "i:renvoi{valeur:nom}",
            "g:Call(func=Name,args=Name,keywords=keyword(value=Name))"} <= ev
    assert "n:M" not in ev and "n:result" not in ev                      # un paramètre, une variable locale : pas des événements
    A = Association()
    for i in range(3):
        A.ajouter(f"d{i}", frozenset({"sort", "list"}), {"n:sorted", "i:renvoi{valeur:appel}"})
    A.ajouter("d3", frozenset({"count", "list"}), {"a:count", "i:renvoi{valeur:appel}"})
    A.ajouter("d4", frozenset({"count", "list"}), {"a:count", "n:len"})
    tri, compte = frozenset({"sort"}), frozenset({"count"})
    assert A.releve("n:sorted", tri, 2.0, -1.0) > 0.3                # log[(3 + 2·4/7) / (5 · 4/7)] = 0,37
    assert A.releve("n:sorted", compte, 2.0, -1.0) < 0
    sans_d0 = Association()
    for i in (1, 2):
        sans_d0.ajouter(f"d{i}", frozenset({"sort", "list"}), {"n:sorted", "i:renvoi{valeur:appel}"})
    sans_d0.ajouter("d3", frozenset({"count", "list"}), {"a:count", "i:renvoi{valeur:appel}"})
    sans_d0.ajouter("d4", frozenset({"count", "list"}), {"a:count", "n:len"})
    for e in ("n:sorted", "a:count", "i:renvoi{valeur:appel}"):
        assert abs(A.releve(e, tri, 2.0, -1.0, exclure="d0") - sans_d0.releve(e, tri, 2.0, -1.0)) < 1e-12
    assert A.releve("n:M", tri, 2.0, -1.0) == 0.0                        # jamais vu : pas relevé
    T = TuteursEnonce(assoc_domaine=A, beta_d=3.0, alpha=2.0, plancher=-1.0)
    T.pour_tache(TACHE)
    portee = Portee().lier(Variable("M", "paramètre", frozenset({"builtins.list"})))
    avec = [o.valeur for o in T.noms("Call.func", portee)]
    T.regler_enonce(beta_d=0.0)
    sans = [o.valeur for o in T.noms("Call.func", portee)]
    assert avec.index("sorted") < sans.index("sorted") and sorted(avec) == sorted(sans)


@pytest.mark.skipif(not PRETS, reason="comptes et tâches non préparés")
def test_marcheur_code_recherche_meilleur_d_abord_avec_reseau():
    """Levier 2. La recherche meilleur d'abord dans l'environnement du marcheur : au tuteur seul (λ = 0) elle trouve
    `return sorted(M, key=sum)` pour MBPP 12 en moins de 1 000 programmes ; avec un petit réseau non entraîné (λ = 1), chaque état garde
    au plus K options (la coupe du solveur), aux log-scores renormalisés, et la recherche rend un résultat complet."""
    import torch
    from code_sachable.bac import Bac
    from code_sachable.demonstrations import Environnement, tuteurs_principaux
    from code_sachable.marcheur import Marcheur, Politique, Specification
    from code_sachable.recherche import RechercheReseau
    from code_sachable.solveur import COUPES
    env = Environnement(tuteurs_principaux())
    with Bac(delai=0.5) as bac:
        r0 = RechercheReseau(env, None, 0.0, budget=1000, temps_max=60).resoudre(TACHE, bac, TACHE["tests"])
        assert r0["resolu"] and "sorted(M, key=sum)" in r0["programme"] and r0["essayes"] <= 1000
        torch.manual_seed(0)
        pol = Politique(Marcheur(d=32, couches=1, tetes=2), torch.device("cpu"))
        R = RechercheReseau(env, pol, 1.0, budget=30, temps_max=60)
        e = env.commencer(TACHE)
        R.ordonner(Specification(TACHE), [e])
        assert len(e.ordre) == COUPES["instr"]
        assert abs(math.log(sum(math.exp(c) for _, c in e.ordre))) < 1e-6
        r1 = R.resoudre(TACHE, bac, TACHE["tests"])
        assert r1["essayes"] <= 30 and r1["etats"] > 0
    # le dédoublonnage : `return ⟨?⟩` qui attend un appel et `return ⟨?⟩` qui attend une opération binaire ont le même texte mais
    # pas la même clé (C4 les confondait et jetait le second)
    from code_sachable.marcheur import cle_partielle
    valeurs = [v for v, _, _ in e.options]
    a = env.suivant(e, valeurs.index("renvoi{valeur:appel}"))
    b = env.suivant(e, valeurs.index("renvoi{valeur:opération_binaire}"))
    assert env.rendre_partiel(a) == env.rendre_partiel(b) and cle_partielle(env, a) != cle_partielle(env, b)


def test_marcheur_code_trait_deja_ecrit_restreint_aux_locaux():
    """Levier 3. À l'argument de `sorted(⟨?⟩, key=⟨_⟩)` (MBPP 12), le trait « déjà écrit » (colonne 4) vaut 1 pour `sorted` en C4
    (« tout ») ; restreint aux variables locales (« locaux »), il ne vaut 1 que pour `v1`, déjà liée ; le paramètre `M` garde son trait
    « paramètre » (colonne 6) ; le modèle garde le réglage dans sa configuration. Les paramètres anonymisés : `M` s'écrit `p1` dans
    le programme lu et dans le texte de l'option, sans toucher un nom qui le contient (`Mx`), et garde son trait « paramètre »."""
    from code_sachable.marcheur import Marcheur, Specification, encoder_pas, jetons, traits_des_options
    spec = Specification(TACHE)
    texte = "def sort_matrix(M):\n    v1 = len(M)\n    ⟨_⟩ = (sorted(⟨?⟩, ⟨_⟩=⟨_⟩))\n"
    options = [["sorted", -0.5], ["M", -1.0], ["v1", -2.0], ["len", -3.0]]
    tout = traits_des_options(spec, texte, options, "tout")
    locaux = traits_des_options(spec, texte, options, "locaux")
    assert list(tout[:, 4]) == [1.0, 1.0, 1.0, 1.0]
    assert list(locaux[:, 4]) == [0.0, 0.0, 1.0, 0.0]
    assert locaux[1, 6] == 1.0 and (tout[:, :4] == locaux[:, :4]).all()
    assert Marcheur(d=32, couches=1, tetes=2, deja_ecrit="locaux").config["deja_ecrit"] == "locaux"
    assert spec.anonymiser("def sort_matrix(M):\n    Mx = sorted(M)") == "def sort_matrix(p1):\n    Mx = sorted(p1)"
    x = encoder_pas(spec, "nom", "Call.args", texte, options, "locaux", anonyme=True)
    assert x["opt"][1] == tuple(jetons("p1")) and x["opt"][0] == tuple(jetons("sorted")) and x["traits"][1, 6] == 1.0
    assert jetons("p1")[0] in x["ctx"] and jetons("M")[0] not in x["ctx"][-40:]
