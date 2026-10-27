"""Vérifie le rendu (code_python/rendu.py) : aller-retour exact, modification qui ne touche que ses octets, renommage dans sa portée."""
from __future__ import annotations

from pathlib import Path

from code_python.analyseur import analyser_sources
from code_python.operations import Index
from code_python.rendu import aller_retour, appliquer, occurrences, plages_permises, seuls_les_octets_concernes

DATES = (Path(__file__).resolve().parent.parent / "ingestion" / "dates.py").read_bytes()
DIFFICILE = '''# -*- coding: utf-8 -*-
"""Doc."""
import os, sys as système  # deux imports
x = (f"a{b!r:>{w}} c" "plain"   # commentaire dans une chaîne concaténée
     f"é{d}")
@décorateur
@ autre . chose (1)
def  g (a, /, b: int = 3, *c, d, e=4, **f) -> None: pass
total = 1 + \\
    2
async def h():
    async with a as (b, c), d:
        async for i in j: await k
    return [y async for y in z if y]
try:
    pass
except (A, B) as erreur:
    raise C from erreur
lambda: (yield)
match x:
    case [1, *reste] if reste: pass
    case {"k": v, **autres}: pass
    case P(a=1) | Q() as q: pass
'''


def test_aller_retour_exact_sur_dates_et_sur_un_fichier_difficile():
    for chemin, source in (("p/dates.py", DATES), ("p/difficile.py", DIFFICILE.encode())):
        index = Index(analyser_sources({chemin: source}).operations())
        identique, defauts, non_atteints = aller_retour(index, index.fichier_par_chemin(chemin))
        assert identique and defauts == [] and non_atteints == 0, (chemin, defauts[:3])


def test_l_aller_retour_n_est_pas_vide():
    """Une feuille dont l'attribut est faux, ou une étendue décalée, fait échouer l'aller-retour."""
    operations = analyser_sources({"p/m.py": "x = 1\ny = x + 2\n"}).operations()
    nom = next(o for o in operations if o["op"] == "creer_noeud" and o["type"] == "nom" and o["attributs"]["nom"] == "y")
    nom["attributs"]["nom"] = "z"
    index = Index(operations)
    identique, defauts, _ = aller_retour(index, index.fichier_par_chemin("p/m.py"))
    assert not identique and defauts
    operations = analyser_sources({"p/m.py": "x = 1\ny = x + 2\n"}).operations()
    etendue = next(o for o in operations if o["op"] == "etendue" and o["debut"] == 6 and o["fin"] == 7)     # le y
    etendue["fin"] = 12
    index = Index(operations)
    assert aller_retour(index, index.fichier_par_chemin("p/m.py"))[1]


def test_remplacer_le_motif_de_forme_date():
    """Le motif de FORME_DATE remplacé : seuls les octets du littéral changent, le fichier se compile."""
    index = Index(analyser_sources({"p/dates.py": DATES}).operations())
    fichier = index.fichier_par_chemin("p/dates.py")
    forme_date = index.denotations[fichier]["FORME_DATE"]
    ecriture = next(o for o in occurrences(index, forme_date) if index.attributs[o]["contexte"] == "écriture")
    affectation = index.entrants[ecriture]["cible#1"][0]
    appel = dict(index.parties[affectation])["valeur"]
    motif = dict(index.parties[appel])["argument#1"]
    assert index.attributs[motif]["texte"] == r'r"d:\d{4}-\d{2}-\d{2}"'
    modification = [{"op": "remplacer", "noeud": motif, "texte": r'r"d:\d{4}(-\d{2}-\d{2})?"'}]
    apres = appliquer(index, fichier, modification)
    assert seuls_les_octets_concernes(DATES, apres, plages_permises(index, modification)) == []
    assert len(apres) - len(DATES) == 3
    compile(apres, "dates.py", "exec")


def test_renommer_une_variable_locale_dans_sa_portee_seulement():
    """Le `n` d'est_annee renommé en `nombre` : ses 3 occurrences changent ; le `n` d'est_jour (autre portée) ne bouge pas."""
    index = Index(analyser_sources({"p/dates.py": DATES}).operations())
    fichier = index.fichier_par_chemin("p/dates.py")
    n_annee = index.denotations[index.calque("p/dates.py", "est_annee")]["n"]
    n_jour = index.denotations[index.calque("p/dates.py", "est_jour")]["n"]
    assert len(occurrences(index, n_annee)) == 3 and n_annee != n_jour
    modification = [{"op": "renommer", "noeud": n_annee, "etiquette": "nombre"}]
    apres = appliquer(index, fichier, modification)
    assert seuls_les_octets_concernes(DATES, apres, plages_permises(index, modification)) == []
    assert apres.count(b"nombre") - DATES.count(b"nombre") == 3
    assert b"    n = _entier(texte)\n    return n is not None and 1 <= n <= 31" in apres          # est_jour intact
    compile(apres, "dates.py", "exec")
