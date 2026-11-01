"""Les tests de M1 (`mesures/couverture_code.py`) sur trois commits réels de CommitPackFT dev, résultats attendus lus à la main.

Les trois commits (numéro de ligne de `data/jeux/code/commitpackft/data.jsonl`) :
- 16420 « Print out errors to log. » ajoute dans une fonction `import logging`, un commentaire, `log = logging.getLogger(__name__)` et
  `log.error(e)` (`e` est la variable du `except` d'avant) ;
- 1180 « Add history to long description » ajoute `readme = open('README.rst').read()` et `history = open('HISTORY.rst').read()`, et
  remplace `long_description = open('README.rst').read()` par `long_description = readme + '\\n\\n' + history` ;
- 605 « Add billing_address and migrate data » importe `models` de `django.db` et ajoute `migrations.AddField(model_name='bill',
  name='billing_address', field=models.CharField(max_length=1024))`.

On vérifie la catégorie de chaque valeur neuve sans le corpus (la copie limitée au fichier d'avant, c1) : les noms visibles (a1), les noms
rendus visibles par le commit (a2), la bibliothèque standard (b), la copie (c1), le message (d1), le nom nouveau (e), le reste (f) ; et
que les valeurs neuves sont exactement celles de `pilote.code_texte.valeurs_neuves` (même définition, même nombre). Sautés si le jeu
CommitPackFT n'est pas sur la machine.
"""

from __future__ import annotations

import json
import sys
import warnings
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mesures import couverture_code as cc  # noqa: E402

pytestmark = pytest.mark.skipif(not cc.DONNEES_COMMITPACKFT.exists(), reason="CommitPackFT absent")


def paquet(numero: int) -> dict:
    with cc.DONNEES_COMMITPACKFT.open(encoding="utf-8") as f:
        for k, ligne in enumerate(f):
            if k == numero:
                d = json.loads(ligne)
                return {"source": "commitpackft", "numero": numero, "sha": d["commit"], "depot": d["repos"].split(",")[0],
                        "message": d["message"], "chemin": "poc/" + d["old_file"], "avant": d["old_contents"], "apres": d["new_contents"]}
    raise KeyError(numero)


def categories(numero: int) -> list[tuple[str, str, str]]:
    """(valeur, sorte, catégorie avec la copie au fichier d'avant seul)."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        r = cc.analyser_fichier(paquet(numero))
    return [(v["valeur"], v["sorte"], cc.categorie(v, 1)) for v in r["valeurs"]]


def test_logging_ajoute():
    c = categories(16420)
    assert ("getLogger", "attribut", "b") in c                 # logging est importé par le commit : getLogger ∈ dir(logging)
    assert ("logging", "module", "b") in c                     # un module de la bibliothèque standard
    assert ("__name__", "référence", "a1") in c                # un nom natif, visible partout
    assert ("logging", "référence", "a2") in c                 # visible au site parce que le commit l'importe juste au-dessus
    assert ("e", "référence", "a1") in c                       # la variable du `except` d'avant
    assert ("log", "définition", "d1") in c                    # « log » est un mot du message, avant le nom nouveau (e)
    assert ("log", "référence", "a2") in c
    assert ("error", "attribut", "f") in c                     # l'objet `log` n'a pas de type connu ; aucune copie dans le fichier
    assert ("# Get the log and write the error to the log file", "commentaire", "f") in c
    assert len(c) == 10


def test_history_long_description():
    c = categories(1180)
    assert ("readme", "définition", "e") in c                  # un nom nouveau, absent du message
    assert ("history", "définition", "d1") in c                # « history » est dans le message
    assert ("readme", "référence", "a2") in c and ("history", "référence", "a2") in c
    assert ("open", "référence", "a1") in c
    assert ("read", "attribut", "c1") in c                     # `open('HISTORY.rst').read()` copie `open('README.rst').read()` à 1 feuille près
    assert ("long_description", "mot-clé", "c1") in c          # le mot-clé d'avant copié, sa valeur changée (1 changement)
    assert ("'HISTORY.rst'", "chaîne", "f") in c and ("'\\n\\n'", "chaîne", "f") in c
    assert len(c) == 9


def test_migration_django():
    c = categories(605)
    assert ("migrations", "référence", "a1") in c              # importé dans le fichier d'avant
    assert ("models", "référence", "a2") in c                  # importé par le commit
    assert ("django.db", "module", "f") in c                   # django n'est ni dans la bibliothèque standard ni installé
    assert ("CharField", "attribut", "f") in c                 # attribut d'un module tiers : pas d'introspection
    assert ("'billing_address'", "chaîne", "d1") in c          # le corps de la chaîne est dans le message
    assert ("billing_address", "attribut", "c1") in c          # `bill.user.billing_address` d'avant, objet changé (1 changement)
    assert ("1024", "nombre", "f") in c
    assert len(c) == 16


def test_memes_valeurs_que_code_texte():
    """Les valeurs neuves de M1 sont celles de la mesure du pilote (`code_texte.valeurs_neuves` sur les mêmes opérations)."""
    from code_python.differences import apparier, arbre_du_fichier, operations
    from pilote.code_texte import valeurs_neuves
    for numero in (16420, 1180, 605):
        p = paquet(numero)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            avant, _ = arbre_du_fichier(p["chemin"], p["avant"])
            apres, _ = arbre_du_fichier(p["chemin"], p["apres"])
        paires = apparier(avant, apres)
        attendues = sorted(v for _, _, v in valeurs_neuves(operations(avant, apres, paires, {k: k for k in avant.noeuds})))
        assert sorted(v["valeur"] for v in cc.valeurs_situees(avant, apres, paires)) == attendues


def test_index_de_copie_deux_changements_au_plus():
    """La copie : même forme, au plus 2 feuilles différentes, la valeur cherchée à sa place ; ancrée si une autre feuille est égale."""
    index = cc.IndexDeCopie()
    index.ajouter(0, "F", ("a", "b", "c", "d"), 0)             # cherche « a » au rang 0
    index.ajouter(1, "F", ("x", "b", "c", "d"), 0)
    trouve: dict = {}
    index._comparer("F", ("a", "y", "z", "d"), trouve)         # 2 différences, « a » à sa place : requête 0 couverte, ancrée (« d »)
    assert trouve == {0: True}
    trouve = {}
    index._comparer("F", ("a", "y", "z", "w"), trouve)         # 3 différences : rien
    assert trouve == {}


def test_noyau_et_message():
    assert cc.noyau("'0.1.1'", "chaîne") == "0.1.1"
    assert cc.noyau("# fix the bug", "commentaire") == "fix the bug"
    assert cc.noyau('"""doc"""', "chaîne isolée") == "doc"
