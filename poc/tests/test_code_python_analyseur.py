"""Vérifie l'analyseur Python (code_python/analyseur.py) : calques, rangs, imports et appels entre fichiers, étendues, ordre des opérations."""
from __future__ import annotations

from code_python.analyseur import analyser_sources
from code_python.operations import Index


def test_f_a_b_differe_de_f_b_a():
    """V3 F5 : le rang est dans le rôle ; `f(a, b)` et `f(b, a)` ont deux formes ; sans le rang, leurs parties se recouvrent."""
    index = Index(analyser_sources({"p/m.py": "def f(a, b):\n    return f(a, b), f(b, a)\n"}).operations())
    appels = sorted((n for n, t in index.types.items() if t == "appel"), key=lambda n: index.etendues[n][1])
    premier, second = (index.forme(a) for a in appels)
    assert premier != second
    assert dict(premier[2])["argument#1"] == ("nom", "a") and dict(second[2])["argument#1"] == ("nom", "b")
    sans_rang = [set(index.forme(a, sans_rang=True)[2]) for a in appels]
    assert sans_rang[0] == sans_rang[1]
    assert all(index.sortants[a]["appelle"] == [index.calque("p/m.py", "f")] for a in appels)


def test_imports_et_appels_entre_fichiers():
    """V3 F8 : `from p.dates import est_date` puis `est_date(x)` → l'appel `appelle→` le calque est_date de l'autre fichier."""
    sources = {"src/p/__init__.py": "",
               "src/p/dates.py": "import re\nFORME = re.compile('d')\n\ndef est_date(base):\n    return FORME.fullmatch(base) is not None\n",
               "src/p/lecteur.py": "from p.dates import est_date\nfrom . import dates as d\nimport p.dates\n\n"
                               "class Lecteur:\n    def lire(self, x):\n        return est_date(x) or d.est_date(x)\n\n"
                               "    def relire(self, x):\n        return self.lire(x) and p.dates.est_date(x)\n"}
    projet = analyser_sources(sources, modules="src")
    index = Index(projet.operations())
    est_date = index.calque("src/p/dates.py", "est_date")
    appelants = {index.noms_de_calque[index.calque_de[a]] for a in index.entrants[est_date]["appelle"]}
    assert appelants == {"lire", "relire"} and len(index.entrants[est_date]["appelle"]) == 3
    relire = index.calque("src/p/lecteur.py", "Lecteur.relire")
    appels_de_relire = [a for a in index.entrants[index.calque("src/p/lecteur.py", "Lecteur.lire")]["appelle"]]
    assert [index.calque_de[a] for a in appels_de_relire] == [relire]          # self.lire(x) : la méthode de la classe
    import_re = next(n for n, t in index.types.items() if t == "nom_importé" and index.attributs[n]["nom"] == "re")
    externe = index.sortants[import_re]["importe"][0]
    assert index.types[externe] == "module_externe" and index.attributs[externe]["catégorie"] == "bibliothèque standard"
    fullmatch = next(n for n, t in index.types.items() if t == "appel" and index.calque_de[n] == est_date)
    assert index.attributs[fullmatch]["résolution"] == "non_résolu"      # FORME.fullmatch : méthode d'une valeur
    assert projet.compteurs["import:interne"] == 3


def test_calques_imbriques_et_etendues():
    """V3 F1 et F7 : projet → dossier → fichier → classe → fonction ; l'étendue d'une fonction décorée commence au `@`."""
    source = "import functools\n\nclass C:\n    @functools.cache\n    def m(self, x: int = 3) -> int:\n        return x\n"
    index = Index(analyser_sources({"p/m.py": source}).operations())
    methode = index.calque("p/m.py", "C.m")
    chemin = [index.types[c] for c in index.chemin_de_calques(methode)]
    assert chemin == ["fonction", "classe", "fichier", "dossier", "projet"]
    _, debut, fin, ligne, ligne_fin = index.etendues[methode]
    assert source.encode()[debut:fin].startswith(b"@functools.cache\n    def m(") and (ligne, ligne_fin) == (4, 6)
    parametres = [p for r, p in index.parties[methode] if r.startswith("paramètre#")]
    assert [index.attributs[p]["nom"] for p in parametres] == ["self", "x"]
    _, d, f, _, _ = index.etendues[parametres[1]]
    assert source.encode()[d:f] == b"x: int = 3"
    defaut = dict(index.parties[parametres[1]])["défaut"]
    assert index.calque_de[defaut] == index.calque("p/m.py", "C")          # le défaut est lu dans l'englobant


def test_operations_en_post_ordre_et_completes():
    """Chaque partie est créée avant le nœud qui la contient ; chaque nœud du modèle est écrit."""
    projet = analyser_sources({"p/m.py": "x = [f(y) for y in range(3) if y]  # commentaire\n"})
    operations = projet.operations()
    crees: set[int] = set()
    for o in operations:
        if o["op"] in ("creer_noeud", "creer_calque"):
            for _, partie in o.get("parties", []):
                assert partie in crees
            crees.add(o["id"])
    assert crees == set(projet.noeuds)
    commentaire = next(o for o in operations if o["op"] == "creer_noeud" and o["type"] == "commentaire_de_fin")
    assert commentaire["attributs"]["texte"] == "# commentaire"
    fichier = projet.noeuds[projet.fichiers["p/m.py"].id]
    assert [projet.noeuds[c].type for _, c in fichier.parties] == ["affectation", "commentaire_de_fin"]   # un élément du bloc
