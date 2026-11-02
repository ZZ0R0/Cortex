"""C1 de PLAN-CODE-CONTRAINTES : le calque des types (typeshed relu, inférence sur un fichier, base takalaya des types).

Le typeshed copié dans `data/connaissance/typeshed/` (celui de Pylance 2026.4.1) est lu en entier (8 s) ; le test est sauté s'il manque.
On vérifie des faits écrits à la main : `re.match` rend `re.Match`, `os.path.join` est `posixpath.join`, la méthode `group` d'une
`re.Match` ; l'inférence suit `m = re.match(...)` jusqu'à `m.group(1).strip().split(",")`, `self.g()` vers la méthode annotée du
fichier, et dit pourquoi elle ne sait pas (`objet de type inconnu`) ; la base `types.rkyv` relit les liens `rend` et `méthode_de`.
"""

from __future__ import annotations

import pytest

from connaissance.typage import TYPESHED, Analyse, Index, ecrire_calque, membres_permis

takalaya = pytest.importorskip("takalaya")

TEXTE = '''import re, os, pathlib
from collections import OrderedDict


class C:
    def f(self, s: str, inconnu):
        m = re.match("a(b)", s)
        x = m.group(1).strip().split(",")
        d = OrderedDict()
        d.update({})
        inconnu.bidule()
        return os.path.join("a", s).lower() + str(self.g(x))

    def g(self, n) -> int:
        return len(n)


class D:
    def __init__(self):
        self.motif = re.compile("x")

    def h(self, p):
        with open(p) as f:
            f.read()
        self.motif.sub("", p)
        pathlib.Path(p).parent.mkdir()
        pathlib.Path(p).with_suffix(".x").unlink()
        return self.fab().upper()

    def fab(self):
        return "abc"
'''


@pytest.fixture(scope="module")
def index():
    if not (TYPESHED / "stdlib" / "builtins.pyi").exists():
        pytest.skip("typeshed absent")
    ix = Index()
    ix.lire_typeshed(journal=lambda s: None)
    return ix


def test_typeshed(index):
    s = index.pointe("re.match")
    assert (s.sorte, s.source, index.retour(s)) == ("fonction", "typeshed-stdlib", {"re.Match"})
    assert index.pointe("os.path.join").qual == "posixpath.join"
    assert index.pointe("re.Match.group").qual == "re.Match.group"
    assert index.retour(index.pointe("builtins.str.split")) == {"builtins.list"}
    assert index.pointe("requests.get").source == "typeshed-tiers"
    permis = membres_permis(index, {"re.Match"})
    assert {"group", "groups", "span"} <= permis and "append" not in permis
    assert "typing.Sequence" in index.mro("builtins.str")


def test_inference(index):
    ix = index.projet()
    ix.ajouter_module("essai", TEXTE, "dépôt", False)
    an = Analyse(ix, "essai", TEXTE)
    octets = TEXTE.encode()
    par_texte = {octets[d:f].decode(): ap for (d, f), ap in an.appels.items()}
    assert par_texte['re.match("a(b)", s)'].cible == "re.match"
    assert par_texte["m.group(1)"].cible == "re.Match.group"
    assert par_texte['m.group(1).strip().split(",")'].cible == "builtins.str.split"
    assert par_texte["d.update({})"].type
    assert par_texte['os.path.join("a", s).lower()'].cible == "builtins.str.lower"
    g = par_texte["self.g(x)"]
    assert (g.cible, g.source, g.type, set(g.valeur)) == ("essai.C.g", "dépôt", True, {"builtins.int"})
    assert par_texte["inconnu.bidule()"].raison == "objet de type inconnu"
    # `with … as f`, un attribut d'instance écrit dans `__init__`, un retour inféré d'une méthode sans annotation
    assert par_texte["f.read()"].type and par_texte["f.read()"].cible.endswith(".read")
    assert par_texte['self.motif.sub("", p)'].cible == "re.Pattern.sub"
    fab = par_texte["self.fab()"]
    assert (fab.source, set(fab.valeur)) == ("dépôt, retour inféré", {"builtins.str"})
    assert par_texte["self.fab().upper()"].cible == "builtins.str.upper"
    # `-> Self` écrit dans `PurePath` : le type du récepteur (`Path`), qui seul a `mkdir` et `unlink`
    assert par_texte["pathlib.Path(p).parent.mkdir()"].cible == "pathlib.Path.mkdir"
    assert par_texte['pathlib.Path(p).with_suffix(".x").unlink()'].cible == "pathlib.Path.unlink"
    # un index de projet n'écrit rien dans l'index commun
    assert "essai" not in index.modules


def test_calque_des_types(tmp_path):
    ix = Index()
    ix.ajouter_module("builtins", "class object: ...\nclass str:\n    def upper(self) -> str: ...\n    def __add__(self, o: str) -> str: ...\n",
                      "typeshed-stdlib", False)
    ix.ajouter_module("t", "class C:\n    def m(self) -> str: ...\ndef f(x: int) -> C: ...\n", "typeshed-stdlib", False)
    bilan = ecrire_calque(ix, tmp_path / "types.rkyv", journal=lambda s: None)
    assert bilan["refusés"] == {}
    a = takalaya.Archive.open(str(tmp_path / "types.rkyv"))
    racines = {a.name(r): r for r in a.root_calques()}
    schema = racines["schéma:types"]
    role = lambda n: a.resolve_name_as("vocabulaire", n, schema, a.vocabulary_id("rôle"))
    vers = lambda de, r: sorted(a.name(x) for x, _ in a.links_in_family(a.id(de), 1, role(r)))
    assert vers("t.f", "rend") == ["t.C"]
    assert vers("t.f", "accepte") == []           # `int` n'est pas une classe de cet index
    assert vers("t.C.m", "méthode_de") == ["t.C"]
    assert vers("t.C.m", "rend") == ["builtins.str"]
    assert vers("builtins.str", "opérateur:+") == ["builtins.str.__add__"]
