"""Vérifie la différence d'arbres en opérations (code_python/differences.py, PLAN-AGENT §11.3) et la convention en texte
(code_python/convention.py, §11.4) sur des modifications types : renommer, ajouter un argument, insérer, retirer et déplacer une
instruction, ajouter une fonction, changer un littéral, ajouter un `si`. Chaque modification est rejouée dans une version jusqu'au
texte d'après octet pour octet ; les opérations s'écrivent en texte, se relisent à l'identique et se rejouent par l'exécuteur en texte.
Le test se saute si le `.so` V3 manque.
"""
from __future__ import annotations

import pytest

from code_python import vers_v3
from code_python.convention import ExecuteurTexte, ecrire_op, lire_op, texte_en_valeur, valeur_en_texte, vue
from code_python.differences import Modification, rejouer
from code_python.jeu_operations import rejouer_en_texte

TK = vers_v3.charger_takalaya_v3()
pytestmark = pytest.mark.skipif(TK is None, reason=f"{vers_v3.CHEMIN_DU_MODULE_V3} manque")

CAS = {
    "renommer": ("def f(a):\n    return a + 1\n", "def f(b):\n    return b + 1\n", "règles"),
    "argument": ("x = f(a)\n", "x = f(a, b)\n", "règles"),
    "instruction": ("def f():\n    a = 1\n    return a\n", "def f():\n    a = 1\n    print(a)\n    return a\n", "règles"),
    "retirer": ("def f():\n    a = 1\n    print(a)\n    return a\n", "def f():\n    a = 1\n    return a\n", "règles"),
    "déplacer": ("def f():\n    a = 1\n    b = 2\n    return a\n", "def f():\n    b = 2\n    a = 1\n    return a\n", "règles"),
    "littéral": ("X = 'a'\n", "X = 'b'\n", "règles"),
    "si": ("def f(x):\n    return x\n", "def f(x):\n    if x:\n        return -x\n    return x\n", "règles"),
    "fonction": ("import os\n\n\ndef f():\n    return 1\n", "import os\n\n\ndef f():\n    return 1\n\n\ndef g(x):\n    return f() + x\n",
                 "règles"),
    # les commentaires et les lignes vides sont des nœuds du bloc (PLAN-AGENT §11.7) : une fonction neuve qui a un commentaire seul, un
    # commentaire de fin de ligne et une ligne vide, puis un commentaire après sa dernière instruction, s'écrit par les seules règles
    "commentaires": ("x = 1\n", "x = 1\n\n\ndef g(a):  # neuve\n    # le calcul\n    b = a + 1  # un de plus\n\n    return b\n    # fin\n",
                     "règles"),
    # un `for` dont un appel intérieur change et dont le rang change (une instruction neuve avant lui) : écrit une seule fois
    "for remplacé et décalé": ("def f():\n    a = 1\n    for m in x:\n        g(m)\n    return a\n",
                               "def f():\n    a = 1\n    b = 2\n    for m in x:\n        g(m, 1)\n    return a\n", "règles"),
    "retirer entre commentaires": ("def f():\n    # a\n    a = 1\n\n    # b\n    b = 2\n    return a\n",
                                   "def f():\n    # a\n    a = 1\n\n    return a\n", "règles"),
    # un générateur seul argument prend les parenthèses de l'appel ; un mot-clé ajouté : elles sont écrites autour de lui (le rendu au plus
    # près écrivait `f(g(t) for t in L, strict=False)`, une erreur de syntaxe : le défaut 1 du plan 3)
    "générateur qui n'est plus seul": ("x = f(g(t) for t in L)\n", "x = f((g(t) for t in L), strict=False)\n", "règles"),
    # l'attribut d'un calque neuf (`asynchrone` d'une fonction) : accepté par son type (takalaya D114 vérifie les liens d'une version)
    "fonction asynchrone neuve": ("x = 1\n", "x = 1\n\n\nasync def g():\n    return 1\n", "règles"),
    # l'élément d'une compréhension contient un nom renommé (son élément est reconstruit, takalaya D78) et change : le reconstruit est
    # délié lui aussi (sinon deux éléments, « au plus 1 », takalaya D114)
    "élément d'une compréhension reconstruit": ("w = [url(u, c(fn)) for u, fn in m()]\n", "w = [url(u, e(c(fn))) for u, fn in m()]\n",
                                                "règles"),
    # takalaya D121 : un élément ajouté à une liste écrite sur plusieurs lignes prend le séparateur de la source (`,\n    `), pas `, `
    "élément ajouté à une liste sur plusieurs lignes": ("x = f(\n    a,\n    b\n)\n", "x = f(\n    a,\n    b,\n    c\n)\n", "règles"),
    "clé ajoutée à un dictionnaire sur plusieurs lignes": ("X = {\n    'a': 1,\n    'b': 2,\n}\n", "X = {\n    'a': 1,\n    'b': 2,\n    'c': 3,\n}\n",
                                                          "règles"),
    "mot-clé inséré entre deux lignes": ("x = g(u,\n      v=1,\n      w=2)\n", "x = g(u,\n      v=1,\n      z=3,\n      w=2)\n", "règles"),
    # D121 : la parenthèse d'un n-uplet dont la première partie change (`[r(c), n) for …]` avant)
    "n-uplet dont la première partie change": ("def f():\n    return [(f'{r(c)} {k}', float(n)) for c, n in l]\n",
                                               "def f():\n    return [(r(c), float(n)) for c, n in l]\n", "règles"),
    # D121 : une instruction existante rangée dans le `sinon` neuf d'un `si` neuf prend l'indentation de son nouveau bloc
    "instruction rangée dans un si neuf": ("def f(a):\n    d = P(a)\n    g = G.l(d)\n", "def f(a):\n    d = P(a)\n    if d.s:\n        g = T.l(d)\n"
                                           "    else:\n        g = G.l(d)\n", "règles"),
    # D122 : un bloc existant rangé sous un `si` neuf : toutes ses lignes suivent (la chaîne sur plusieurs lignes garde sa valeur)
    "bloc rangé sous un si neuf": ("def f():\n    for k in m:\n        p(k)\n        q = \'\'\'a\nb\'\'\'\n",
                                   "def f():\n    if x:\n        for k in m:\n            p(k)\n            q = \'\'\'a\nb\'\'\'\n", "règles"),
    # D122 : une comparaison existante sous un `&` neuf garde ses parenthèses (sinon `c == t & r`, un autre programme)
    "priorité d'une partie existante": ("j = int((c == t).sum())\n", "j = int(((c == t) & r).sum())\n", "règles"),
    "n-uplet d'un élément qui en reçoit un second": ("t = (a,)\n", "t = (a, b)\n", "règles"),
}


@pytest.mark.parametrize("nom", sorted(CAS))
def test_chaque_modification_se_rejoue_octet_pour_octet(nom):
    avant, apres, niveau = CAS[nom]
    m = rejouer(TK, Modification("poc/m.py", avant, apres))
    assert m.niveau == niveau, (nom, m.niveau, m.ops)
    ops = [{k: v for k, v in o.items() if not k.startswith("_")} for o in m.ops]
    preuve = rejouer_en_texte(m, ops, apres)
    assert preuve["texte : aller-retour"] and preuve["texte : rejeu exact"], preuve


def test_le_renommage_s_ecrit_renommer():
    m = rejouer(TK, Modification("poc/m.py", "def f(a):\n    return a\n", "def f(b):\n    return b\n"))
    assert [o["op"] for o in m.ops].count("renommer") == 2


def test_les_valeurs_se_relisent():
    for valeur in ["strict", "a b", 1, "1", True, "True", "true", ["<", "<="], '"x"', "#c", "$1", None]:
        assert texte_en_valeur(valeur_en_texte(valeur)) == valeur


def test_une_operation_illisible_ou_un_neuf_inconnu_rend_une_erreur():
    m = rejouer(TK, Modification("poc/m.py", "x = 1\n", "x = 2\n"))
    t, fichier = m.base
    version = t.m.open_version(fichier)
    e = ExecuteurTexte(t, version)
    assert e.executer("<op> lier #1 corps#1 $9 </op>") == "erreur : $9 inconnu"
    assert e.executer("<op> voler #1 </op>").startswith("erreur : opération illisible")
    texte = ecrire_op({"op": "créer", "id": "$1", "type": "littéral", "calque": fichier, "parties": [], "attributs": {"texte": "3", "sorte": "int"}})
    assert lire_op(texte)["attributs"] == {"texte": "3", "sorte": "int"}
    assert e.executer(texte).startswith("ok $1 = #")
    assert vue(t, fichier).startswith(f"#{fichier} fichier")


def test_une_ligne_vide_deplacee_garde_ses_blancs():
    """Une `ligne_vide` existante rangée ailleurs (ce qu'un modèle peut écrire) : son texte va avec elle, rien n'est doublé (takalaya
    D107 : un nœud fait de blancs porte son texte, la suite du gabarit ne le répète pas) ; et l'appariement choisit, entre deux lignes
    vides identiques, celle qui est à la même place (aucun déplacement dans le jeu)."""
    from code_python.differences import Executeur, apparier, base_d_avant, operations
    a, b, c, e = ("def a():\n    return 1\n\n\n", "def b():\n    return 2\n\n\n", "def c():\n    return 3\n\n\n", "def e():\n    return 5\n")
    avant, apres = a + b + e, a + c + b + e
    t, fichier, arbre_avant, arbre_apres, v3 = base_d_avant(TK, "poc/m.py", avant, apres)
    paires = apparier(arbre_avant, arbre_apres)
    vides_avant = [x for _, x in arbre_avant.noeuds[arbre_avant.racine].parties if arbre_avant.noeuds[x].type == "ligne_vide"]
    vides_apres = [x for _, x in arbre_apres.noeuds[arbre_apres.racine].parties if arbre_apres.noeuds[x].type == "ligne_vide"]
    assert [paires.get(x) for x in vides_apres] == [vides_avant[0], None, vides_avant[1]]
    for x in vides_apres:                               # le mauvais appariement : la seconde ligne vide d'avant va entre c et b
        paires.pop(x, None)
    paires[vides_apres[0]], paires[vides_apres[1]] = vides_avant
    version = t.m.open_version(fichier)
    Executeur(t, version).appliquer(operations(arbre_avant, arbre_apres, paires, v3))
    assert t.m.render_source(fichier, version) == apres
    t.m.fold_into(version)
    assert t.m.source(fichier) == apres


def test_une_methode_sortie_de_sa_classe_change_de_parent():
    """Une méthode sortie de sa classe : l'opération `déplacer` (takalaya D108) réécrit son `dans→` et son nom ; après `fold_into`, son
    parent est le fichier et son nom s'y résout. Le texte d'après est retrouvé (ici avec la mise en forme : le corps change
    d'indentation, ce que les règles ne réécrivent pas dans un texte existant)."""
    avant = "class C:\n    def m(self):\n        return 1\n\n\ndef f():\n    return 2\n"
    apres = "class C:\n    pass\n\n\ndef m(self):\n    return 1\n\n\ndef f():\n    return 2\n"
    m = rejouer(TK, Modification("poc/m.py", avant, apres))
    assert m.niveau in ("règles", "textes des nœuds neufs", "mise en forme"), m.niveau
    deplacements = [o for o in m.ops if o["op"] == "déplacer"]
    assert len(deplacements) == 1
    assert lire_op(ecrire_op(deplacements[0])) == deplacements[0]
    t, fichier = m.base
    version = t.m.open_version(fichier)
    from code_python.differences import Executeur
    Executeur(t, version).appliquer(m.ops)
    assert t.m.render_source(fichier, version) == apres
    methode = deplacements[0]["calque"]
    assert t.m.version_resolve_name(version, "m", fichier) == methode
    t.m.fold_into(version)
    assert t.m.calque_parent(methode) == fichier and t.m.resolve_name("m", fichier) == methode


def test_deux_fonctions_internes_de_meme_nom_sorties_au_fichier():
    """Deux fonctions internes `compare` (dans deux fonctions) sorties au premier niveau sous d'autres noms : la seconde ne prend pas le
    nom que la première vient de prendre dans le fichier (le cas de CommitPackFT n° 41472)."""
    avant = ("def test_a():\n    def compare(x):\n        return x\n    yield compare, 1\n\n\n"
             "def test_b():\n    def compare(x):\n        return x\n    yield compare, 2\n")
    apres = ("def compare_a(x):\n    return x\n\n\ndef test_a():\n    yield compare_a, 1\n\n\n"
             "def compare_b(x):\n    return x\n\n\ndef test_b():\n    yield compare_b, 2\n")
    m = rejouer(TK, Modification("poc/m.py", avant, apres))
    assert m.niveau in ("règles", "textes des nœuds neufs", "mise en forme"), m.niveau


def test_un_lien_de_structure_sur_un_compose_est_refuse():
    """takalaya D120 : `lier #appel mot_clé#1 $k` est refusé (les parties d'un composé sont son squelette) ; on crée l'appel neuf puis on
    remplace (le défaut 5 du plan 3 : le lien était accepté et rien ne s'écrivait)."""
    texte = "x = f(a)\ny = g(b=1)\n"            # un argument nommé quelque part : ses attributs ont leurs règles (vers_v3.regles_d_attributs)
    m = rejouer(TK, Modification("poc/m.py", texte, texte))
    t, fichier = m.base
    appel = min((n for n in t.noeuds_du_fichier[fichier] if t.type_de(n) == "appel"), key=lambda n: t.m.span(n)[1])
    version = t.m.open_version(fichier)
    executeur = ExecuteurTexte(t, version)
    assert executeur.executer("<op> créer $1 littéral dans=#%d texte=False sorte=bool </op>" % fichier).startswith("ok")
    assert executeur.executer("<op> créer $2 argument_nommé dans=#%d valeur:$1 nom=strict </op>" % fichier).startswith("ok")
    refus = executeur.executer("<op> lier #%d mot_clé#1 $2 </op>" % appel)
    assert refus.startswith("erreur") and "composé" in refus, refus
    assert t.m.render_source(fichier, version) == texte
