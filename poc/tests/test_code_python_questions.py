"""Vérifie les questions sur le code (code_python/questions.py) et le répondeur direct (code_python/repondeur.py) sur un petit dépôt :
le répondeur, qui ne lit que les opérations, retrouve 100 % des corrigés ; le corrigé recalculé sur `ast` seul concorde."""
from __future__ import annotations

from code_python.analyseur import Projet
from code_python.operations import Index
from code_python.questions import corrige_independant, generer
from code_python.repondeur import Repondeur

FICHIERS = {
    "poc/__init__.py": "",
    "poc/outils/__init__.py": "",
    "poc/outils/dates.py": "import re\nFORME = re.compile('d')\n\n\ndef est_date(base, *autres, strict=True, **options):\n"
                           "    n = len(base)\n    if strict:\n        n = n + 1\n    return FORME.fullmatch(base) is not None\n\n\n"
                           "class Lecteur(object):\n    def lire(self, x):\n        return est_date(x)\n",
    "poc/appli.py": "from outils.dates import FORME, Lecteur, est_date\nfrom outils import dates\n\n\n"
                    "class LecteurStrict(Lecteur):\n    def lire(self, x):\n        return est_date(x, strict=True) and FORME.match(x)\n\n\n"
                    "def principal(lignes):\n    total = 0\n    for ligne in lignes:\n        total += dates.est_date(ligne)\n"
                    "    return [LecteurStrict().lire(l) for l in lignes], total\n",
}


def test_le_repondeur_direct_retrouve_tous_les_corriges(tmp_path):
    for chemin, texte in FICHIERS.items():
        (tmp_path / chemin).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / chemin).write_text(texte, encoding="utf-8")
    projet = Projet("essai", {"racine": tmp_path, "dossier": "poc", "modules": "poc", "exclus": []}).analyser()
    questions = generer(projet, nombre=18, graine=7)
    assert len(questions) >= 12 and {q["sorte"] for q in questions} >= {"callers", "params", "readers", "bases", "importers"}
    repondeur = Repondeur(Index(projet.operations()))
    assert [repondeur.repondre(q["question"]) for q in questions] == [q["corrige"] for q in questions]
    for q in questions:
        independant = corrige_independant(q, tmp_path)
        assert independant is None or independant == q["corrige"], q
    assert repondeur.repondre("Which functions call `est_date` (defined in `poc/outils/dates.py`)?") == \
        ["poc/appli.py::LecteurStrict.lire", "poc/appli.py::principal", "poc/outils/dates.py::Lecteur.lire"]
    assert repondeur.repondre("Which functions read the module-level name `FORME` defined in `poc/outils/dates.py`?") == \
        ["poc/appli.py::LecteurStrict.lire", "poc/outils/dates.py::est_date"]       # LecteurStrict.lire la lit par un import
    assert repondeur.repondre("What are the parameters of `est_date` in `poc/outils/dates.py`, in order?") == \
        ["base", "*autres", "strict", "**options"]
    assert repondeur.repondre("On which lines is the variable `n` of the function `est_date` in `poc/outils/dates.py` assigned?") == [6, 8]
