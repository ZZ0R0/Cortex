"""Tests du jeu de remplissage de trous (P3 de PLAN-INTELLIGENCE) : `trous/generer.py`, `trous/jeu.py`.

1. Trois trous d'un vrai fichier de la bibliothèque standard, relus dans la base takalaya : la fonction avec le trou plus le texte
   supprimé redonnent le texte de la fonction dans la base, octet pour octet ; le texte supprimé est l'étendue du nœud retiré ; la cible
   typée a les types et les rôles des nœuds de la base.
2. L'origine des feuilles, sur un cas écrit à la main (boucle retirée) et sur un cas réel (`raise io.UnsupportedOperation("fileno")`).
3. Le partage sans fuite, sur le jeu écrit : un fichier n'a qu'un côté, aucune fonction de dev ou de test n'est dans le train, aucun
   fichier d'évaluation de CommitPackFT n'est une source, dev et test ≤ 5 000.
"""

from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from connaissance.sources import BASES  # noqa: E402
from trous import generer  # noqa: E402
from trous.generer import (BASES_SOURCES, Classeur, Fichier, arbre_du_texte, cote_du_fichier, formes, h64)  # noqa: E402

BASES_PRESENTES = all((BASES / f"code-{b}.rkyv").exists() for b in BASES_SOURCES)
JEU_PRESENT = (generer.SORTIE / "index.npy").exists() and (generer.SORTIE / "manifeste.json").exists()


@pytest.fixture(scope="module")
def contexte():
    if not BASES_PRESENTES:
        pytest.skip("bases code-*.rkyv absentes")
    from connaissance.recherche import Corpus
    generer.PREP = generer.preparer(Corpus(["stdlib", "tiers", "commitpackft"]), journal=lambda s: None)
    generer.initialiser()
    return generer.CTX


def indice_du_fichier(ctx, base: str, chemin: str) -> int:
    return next(i for i, f in enumerate(ctx.corpus.par_nom[base].fichiers) if f["chemin"] == chemin)


# ─────────────────────────── 1. trois trous reconstruits octet pour octet ───────────────────────────

def test_trois_trous_reconstruits_octet_pour_octet(contexte):
    fi = indice_du_fichier(contexte, "stdlib", "stdlib/json/decoder.py")
    r = generer.traiter_fichier(("stdlib", fi))
    assert r["échec"] is None and len(r["trous"]) >= 3
    b = contexte.corpus.par_nom["stdlib"]
    source = b.a.source(b.fichiers[fi]["calque"]).encode("utf-8")
    sortes = set()
    for t in r["trous"][:3]:
        sortes.add(t["trou"]["sorte"])
        # le texte : avec trou + supprimé = la fonction dans la base
        recompose = (t["texte_avec_trou"][:t["position"]] + t["texte_supprimé"] +
                     t["texte_avec_trou"][t["position"] + len(t["marque"]):]).encode("utf-8")
        _, d, f = b.a.span(t["fonction"]["calque"])
        assert recompose == source[d:f]
        assert t["texte_avec_trou"].count(t["marque"]) == 1
        # le nœud retiré : son étendue dans la base est le texte supprimé
        fichier, d2, f2 = b.a.span(t["trou"]["noeud"])
        assert fichier == b.fichiers[fi]["calque"] and source[d2:f2] == t["texte_supprimé"].encode("utf-8")
        # la cible typée : chaque nœud a le type du nœud de la base, et les mêmes parties (rôle → enfant)
        ids = t["ids_base"]
        assert len(ids) == len(t["cible"]) == t["trou"]["taille"] and None not in ids
        for i, n in enumerate(t["cible"]):
            assert b.type_de(ids[i]) == n["type"]
            parties_base = {(b.nom_de_role(ro), v) for ro, v in b.a.parts(ids[i])
                            if not b.nom_de_role(ro).startswith("attribut:") and b.nom_de_role(ro) not in ("octet", "dans")}
            assert parties_base == {(t["cible"][c]["rôle"], ids[c]) for c in n["enfants"]}
        # le parent : le rôle du trou est une partie du parent dans la base (ou un lien du calque de la fonction)
        if t["trou"]["parent"] != t["fonction"]["calque"]:
            assert (t["trou"]["rôle"], t["trou"]["noeud"]) in {(b.nom_de_role(ro), v) for ro, v in b.a.parts(t["trou"]["parent"])}
    assert len(sortes) == 3                    # les trois premiers trous d'une fonction sont de trois sortes différentes


def test_le_tirage_ne_depend_pas_de_k(contexte):
    fi = indice_du_fichier(contexte, "stdlib", "stdlib/json/decoder.py")
    generer.K_TROUS = 3
    a = generer.traiter_fichier(("stdlib", fi))
    generer.K_TROUS = 7
    b = generer.traiter_fichier(("stdlib", fi))
    assert [t["id"] for t in a["trous"]] == [t["id"] for t in b["trous"] if t["rang"] <= 3]


# ─────────────────────────── 2. l'origine des feuilles ───────────────────────────

class _CorpusVide:
    """Un corpus sans base : aucun import ne se résout, aucune copie (on teste la portée, le littéral, le nom nouveau)."""
    par_nom = {"stdlib": None}
    bases = []

    def resoudre_import(self, *a):
        return None

    def module(self, *a):
        return None


class _ContexteVide:
    corpus = _CorpusVide()
    prep = {}

    def bases_de_copie(self, base):
        return []


def test_origine_des_feuilles_boucle_ecrite_a_la_main():
    texte = ("import os\n"
             "def f(xs, y):\n"
             "    total = 0\n"
             "    for x in xs:\n"
             "        total += g(x, y)\n"
             "    return os.path.join(total, 'a.txt')\n")
    arbre = arbre_du_texte("p/m.py", texte)
    F = Fichier(arbre, "p/m.py", False)
    c = Classeur(_ContexteVide(), "stdlib", 0, {"projet": "p", "chemin": "p/m.py"}, F, formes(arbre))
    N = arbre.noeuds
    fonction = next(n for n in arbre.prefixe if N[n].type == "fonction")
    boucle = next(n for n in arbre.prefixe if N[n].type == "boucle_pour")
    ordre, pile = [], [boucle]
    while pile:
        y = pile.pop()
        ordre.append(y)
        pile.extend(e for _, e in reversed(N[y].parties))
    feuilles, portee = c.classer_trou(fonction, boucle, ordre, np.empty(0, np.uint32), None)
    vu = [(fe["valeur"], fe["sorte"], fe["origine"], fe["sous"]) for fe in feuilles]
    assert vu == [
        ("x", "définition", "nom_nouveau", ""),                               # la cible du for : liée seulement dans le trou
        ("xs", "référence", "portée", "fonction"),                             # un paramètre
        ("total", "définition", "portée", "fonction"),                         # liée hors du trou (`total = 0`)
        ("g", "référence", "irréductible", "nom non lié"),                     # liée nulle part, pas d'import, pas de copie
        ("x", "référence", "portée", "lié plus haut dans le trou"),             # le `x` créé par le trou
        ("y", "référence", "portée", "fonction"),
    ]
    assert portee["fonction"] == ["total", "xs", "y"]                          # `x` n'est lié que dans le trou : pas visible
    # le littéral voisin : `'a.txt'` retiré, `'b.txt'` ailleurs dans le fichier → édition
    texte2 = texte.replace("    total = 0\n", "    total = 'b.txt'\n")
    arbre2 = arbre_du_texte("p/m.py", texte2)
    F2 = Fichier(arbre2, "p/m.py", False)
    c2 = Classeur(_ContexteVide(), "stdlib", 0, {"projet": "p", "chemin": "p/m.py"}, F2, formes(arbre2))
    N2 = arbre2.noeuds
    lit = next(n for n in arbre2.prefixe if N2[n].type == "littéral" and N2[n].attributs.get("texte") == "'a.txt'")
    fonction2 = next(n for n in arbre2.prefixe if N2[n].type == "fonction")
    fe = c2.classer_trou(fonction2, lit, [lit], np.empty(0, np.uint32), None)[0][0]
    assert (fe["origine"], fe["sous"], fe["voisin"]) == ("littéral", "édité", "'b.txt'")


def test_origine_des_feuilles_cas_reel(contexte):
    """`raise io.UnsupportedOperation("fileno")` dans `stdlib/_android_support.py` (BinaryLogStream.fileno) : `io` est importé par le
    fichier (portée du fichier) ; `UnsupportedOperation` se résout dans la base stdlib par `resoudre_import("io", …)`."""
    fi = indice_du_fichier(contexte, "stdlib", "stdlib/_android_support.py")
    b = contexte.corpus.par_nom["stdlib"]
    source = b.a.source(b.fichiers[fi]["calque"]).encode("utf-8")
    debut = source.index(b'io.UnsupportedOperation("fileno")')
    t = generer.trou_du_noeud("stdlib", fi, debut, "appel")
    assert t is not None and t["trou"]["sorte"] == "appel" and t["texte_supprimé"] == 'io.UnsupportedOperation("fileno")'
    par_valeur = {fe["valeur"]: fe for n in t["cible"] for fe in n["feuilles"]}
    assert (par_valeur["io"]["origine"], par_valeur["io"]["sous"]) == ("portée", "fichier")
    assert par_valeur["io"]["pointé"] is not None
    fe = par_valeur["UnsupportedOperation"]
    assert fe["origine"] == "import" and fe["sous"] == "base stdlib"
    assert contexte.corpus.decrire(fe["pointé"])["nom"] == "UnsupportedOperation"
    assert t["trou"]["rôle"] == "exception" and t["trou"]["type_parent"] == "lever"


# ─────────────────────────── 3. le partage sans fuite ───────────────────────────

def test_cote_du_fichier_deterministe_et_proportions():
    cotes = Counter(cote_du_fichier(h64(f"fichier {i}")) for i in range(100_000))
    assert cotes == Counter(cote_du_fichier(h64(f"fichier {i}")) for i in range(100_000))
    assert 0.975 < cotes[0] / 100_000 < 0.985 and 0.008 < cotes[1] / 100_000 < 0.012 and 0.008 < cotes[2] / 100_000 < 0.012


@pytest.mark.skipif(not JEU_PRESENT, reason="jeu de trous non écrit")
def test_partage_sans_fuite():
    from trous.jeu import JeuDeTrous
    jeu = JeuDeTrous()
    x = jeu.index
    prep = np.load(generer.PREPARATION)
    # un fichier (base, numéro) n'a qu'un côté, et c'est celui du hachage de son texte
    cles = x["base"].astype(np.int64) << 32 | x["fichier"].astype(np.int64)
    paires = set(zip(cles.tolist(), x["cote"].tolist()))
    assert len(paires) == len(set(cles.tolist()))
    for k, base in enumerate(BASES_SOURCES):
        m = x["base"] == k
        if not m.any():
            continue
        fich = x["fichier"][m].astype(np.int64)
        assert prep[f"{base}|autorise"][fich].all()                       # aucun talon, aucun CommitPackFT hors train
        assert (prep[f"{base}|cote"][fich] == x["cote"][m]).all()
    # aucun fichier de dev ou de test n'a le texte d'un fichier de train
    empreintes = {c: set() for c in range(3)}
    for k, base in enumerate(BASES_SOURCES):
        for c in range(3):
            m = (x["base"] == k) & (x["cote"] == c)
            empreintes[c] |= set(prep[f"{base}|empreinte"][x["fichier"][m].astype(np.int64)].tolist())
    assert not (empreintes[0] & empreintes[1]) and not (empreintes[0] & empreintes[2]) and not (empreintes[1] & empreintes[2])
    # aucune fonction de dev ou de test n'a le texte d'une fonction de train
    train = set(x["fonction"][x["cote"] == 0].tolist())
    assert not (set(x["fonction"][x["cote"] == 1].tolist()) & train)
    assert not (set(x["fonction"][x["cote"] == 2].tolist()) & train)
    # dev et test : au plus 5 000, rang ≤ 3
    for c in (1, 2):
        assert 0 < (x["cote"] == c).sum() <= generer.DEV_TEST_MAX
        assert (x["rang"][x["cote"] == c] <= generer.TROUS_PRINCIPAUX).all()
