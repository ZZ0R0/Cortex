"""L'application d'une modification de code par les opérations, dans une copie temporaire du dépôt, avec ses tests (scène 3 de PLAN-AGENT).

À quoi ça sert : prouver que modifier le graphe puis rendre le texte donne un fichier juste : seuls les octets concernés changent, le
fichier se compile, et les tests passent — sans jamais toucher au dépôt (la copie est faite dans un dossier temporaire).

Ce qu'il fait :
1. `essayer(...)` : copie `poc/` (sans `data/`), y écrit les fichiers rendus après modification, compile, lance pytest sur les tests
   donnés, rend le résultat ;
2. `demonstrations()` : les deux exemples demandés — le motif de FORME_DATE dans dates.py (`d:\\d{4}(-\\d{2}-\\d{2})?`, qui accepte
   « d:1899 »), et le renommage du `n` local d'est_annee ;
3. `renommages_au_hasard(n)` : n variables locales de fonction tirées au hasard dans poc/, chacune renommée ; on vérifie que seules ses
   occurrences changent, que le fichier se compile, et que le programme compilé est le même (même bytecode, le nom substitué).

Lancement : `cd poc && ../.venv/bin/python -m code_python.modification --temporaire <dossier>`.
"""

from __future__ import annotations

import argparse
import dis
import json
import random
import shutil
import subprocess
import tempfile
import types as types_python
from pathlib import Path

from code_python.analyseur import RACINE_POC, SORTIE, Projet
from code_python.operations import Index, lire_dossier
from code_python.verifier import famille_d_instruction
from code_python.rendu import appliquer, occurrences, plages_permises, seuls_les_octets_concernes

GRAINE = 20261027


def copier_poc(destination: Path) -> Path:
    """Copie `poc/` sans `data/` ni les caches dans `destination/poc` ; rend ce chemin."""
    cible = destination / "poc"
    shutil.copytree(RACINE_POC, cible, ignore=shutil.ignore_patterns("data", "__pycache__", ".pytest_cache", "*.pyc"))
    return cible


def essayer(index: Index, modifications_par_fichier: dict[str, list[dict]], tests: list[str], temporaire: Path) -> dict:
    """Applique les modifications (chemin relatif au dépôt → opérations), vérifie octets et compilation, lance les tests dans une copie.

    Exemple : `essayer(index, {"poc/ingestion/dates.py": [{"op": "remplacer", ...}]}, ["tests/test_dates.py"], Path("/tmp/x"))`.
    """
    dossier = Path(tempfile.mkdtemp(prefix="modification-", dir=temporaire))
    copie = copier_poc(dossier)
    resultat: dict = {"fichiers": {}}
    for chemin, modifications in modifications_par_fichier.items():
        fichier = index.fichier_par_chemin(chemin)
        avant = index.textes[fichier]
        apres = appliquer(index, fichier, modifications)
        hors = seuls_les_octets_concernes(avant, apres, plages_permises(index, modifications))
        try:
            compile(apres, chemin, "exec")
            compile_ok = True
        except SyntaxError as erreur:
            compile_ok = f"SyntaxError: {erreur}"
        (copie / chemin.removeprefix("poc/")).write_bytes(apres)
        resultat["fichiers"][chemin] = {"octets_avant": len(avant), "octets_apres": len(apres), "octets_hors_des_noeuds": hors,
                                       "compile": compile_ok, "diff": difference_lisible(avant, apres)}
    processus = subprocess.run([str(RACINE_POC.parent / ".venv" / "bin" / "python"), "-m", "pytest", "-q", "-p", "no:cacheprovider",
                                *tests], cwd=copie, capture_output=True, text=True, timeout=900)
    resultat["tests"] = {"commande": "pytest -q " + " ".join(tests), "code": processus.returncode,
                         "fin": processus.stdout.strip().splitlines()[-1] if processus.stdout.strip() else processus.stderr[-500:]}
    if processus.returncode != 0:
        resultat["tests"]["echecs"] = [l for l in processus.stdout.splitlines() if l.startswith(("FAILED", "E   "))][:10]
    shutil.rmtree(dossier)
    return resultat


def difference_lisible(avant: bytes, apres: bytes) -> list[str]:
    """Les lignes changées, avant → après (pour le rapport)."""
    import difflib
    return [l for l in difflib.unified_diff(avant.decode().splitlines(), apres.decode().splitlines(), lineterm="", n=0)
            if l.startswith(("-", "+")) and not l.startswith(("---", "+++"))]


def motif_de_forme_date(index: Index) -> int:
    """Le nœud littéral du motif de FORME_DATE : FORME_DATE (symbole du fichier) → son affectation → re.compile(…) → argument#1."""
    fichier = index.fichier_par_chemin("poc/ingestion/dates.py")
    symbole = index.denotations[fichier]["FORME_DATE"]
    ecriture = next(o for o in occurrences(index, symbole) if index.attributs[o]["contexte"] == "écriture")
    affectation = index.entrants[ecriture]["cible#1"][0]
    appel = dict(index.parties[affectation])["valeur"]
    return dict(index.parties[appel])["argument#1"]


def assertion_de_d1899(index: Index) -> int:
    """Le nœud `not est_date("d:1899")` du test test_est_date_refuse_un_nom_au_prefixe_de_date (qui suppose l'ancien motif)."""
    test = index.calque("poc/tests/test_dates.py", "test_est_date_refuse_un_nom_au_prefixe_de_date")
    for noeud, type_ in index.types.items():
        if type_ == "opération_unaire" and index.chemin_de_calques(noeud)[1] == test:
            appel = dict(index.parties[noeud])["opérande"]
            argument = dict(index.parties.get(appel, [])).get("argument#1")
            if argument and index.attributs[argument].get("texte") == '"d:1899"':
                return noeud
    raise KeyError("not est_date(\"d:1899\")")


def demonstrations(index: Index, temporaire: Path) -> dict:
    """Les modifications demandées, chacune essayée dans une copie de poc/ avec les tests de dates."""
    motif = motif_de_forme_date(index)
    nouveau_motif = [{"op": "remplacer", "noeud": motif, "texte": r'r"d:\d{4}(-\d{2}-\d{2})?"'}]
    n_annee = index.denotations[index.calque("poc/ingestion/dates.py", "est_annee")]["n"]
    renommage = [{"op": "renommer", "noeud": n_annee, "etiquette": "nombre"}]
    test_mis_a_jour = [{"op": "remplacer", "noeud": assertion_de_d1899(index), "texte": 'est_date("d:1899")'}]
    tests = ["tests/test_dates.py"]
    return {
        "motif de FORME_DATE seul": essayer(index, {"poc/ingestion/dates.py": nouveau_motif}, tests, temporaire),
        "motif de FORME_DATE et test mis à jour": essayer(index, {"poc/ingestion/dates.py": nouveau_motif,
                                                                 "poc/tests/test_dates.py": test_mis_a_jour}, tests, temporaire),
        "renommage du n d'est_annee": essayer(index, {"poc/ingestion/dates.py": renommage}, tests, temporaire),
    }


def meme_programme(avant: types_python.CodeType, apres: types_python.CodeType, ancien: str, nouveau: str,
                   portee: str) -> str | None:
    """Les deux codes sont-ils le même programme, au nom renommé près, et le renommage est-il resté dans sa portée ? Rend None si oui,
    sinon la première différence.

    Ce qui est comparé, récursivement dans les codes imbriqués : la suite des opérations à l'identique, et, pour chaque opération, le
    multi-ensemble de ses arguments lus par leur nom (pas par leur indice : Python range `co_cellvars` par ordre alphabétique, un
    renommage peut décaler les indices et l'ordre des `MAKE_CELL` sans changer le programme) ; `co_names` (globaux et attributs) à
    l'identique ; les autres tables de noms comme multi-ensembles. `ancien` peut être devenu `nouveau` SEULEMENT dans le code
    de la portée renommée (`portee`, son `co_qualname`) et dans les codes qu'elle contient.

    Exemple : renommer le `n` d'est_annee → seul le code `est_annee` voit `n` devenir `renomme_n` ; le `n` d'est_jour doit rester `n`.
    """
    # le nom désigne le symbole renommé : dans le code de sa portée (local ou cellule), et dans un code interne où il est libre
    if avant.co_qualname == portee:
        dans_la_portee = True
    else:
        dans_la_portee = avant.co_qualname.startswith(portee + ".") and ancien in avant.co_freevars

    def substituer(nom):
        if isinstance(nom, tuple):
            return tuple(substituer(n) for n in nom)
        return nouveau if (dans_la_portee and nom == ancien) else nom

    if avant.co_names != apres.co_names:          # globaux et attributs : un renommage de variable locale n'y touche jamais
        return f"co_names de {avant.co_qualname}"
    for attribut in ("co_varnames", "co_cellvars", "co_freevars"):
        if attribut != "co_freevars" and avant.co_qualname != portee:
            if getattr(avant, attribut) != getattr(apres, attribut):
                return f"{attribut} de {avant.co_qualname}"
            continue
        if sorted(substituer(n) for n in getattr(avant, attribut)) != sorted(getattr(apres, attribut)):
            return f"{attribut} de {avant.co_qualname}"
    instructions_avant, instructions_apres = list(dis.get_instructions(avant)), list(dis.get_instructions(apres))
    if [i.opname for i in instructions_avant] != [i.opname for i in instructions_apres]:
        return f"suite des instructions de {avant.co_qualname}"
    arguments_avant: dict[str, list] = {}
    arguments_apres: dict[str, list] = {}
    for ia, ib in zip(instructions_avant, instructions_apres):
        if isinstance(ia.argval, types_python.CodeType):
            difference = meme_programme(ia.argval, ib.argval, ancien, nouveau, portee)
            if difference:
                return difference
            continue
        variable = famille_d_instruction(ia.opname) in ("FAST", "DEREF")
        arguments_avant.setdefault(ia.opname, []).append(canonique(substituer(ia.argval) if variable else ia.argval))
        arguments_apres.setdefault(ib.opname, []).append(canonique(ib.argval))
    for opname, liste in arguments_avant.items():
        if sorted(liste) != sorted(arguments_apres[opname]):
            return f"arguments de {opname} dans {avant.co_qualname}"
    return None


def canonique(valeur) -> str:
    """Une écriture de la valeur qui ne dépend pas de l'ordre d'un ensemble (`frozenset` d'une constante `in {…}`)."""
    if isinstance(valeur, (set, frozenset)):
        return "{" + ", ".join(sorted(canonique(v) for v in valeur)) + "}"
    if isinstance(valeur, tuple):
        return "(" + ", ".join(canonique(v) for v in valeur) + ")"
    return repr(valeur)


def masque_par_une_comprehension(index: Index, symbole: int) -> bool:
    """Une compréhension de liste, d'ensemble ou de dictionnaire de la même fonction lie-t-elle le même nom ? (Python 3.13 met ces
    compréhensions dans le code de la fonction, PEP 709 : les deux variables y partagent une case, le bytecode change au renommage
    alors que le programme est le même.)"""
    fonction, nom = index.calque_de[symbole], index.attributs[symbole]["nom"]
    for calque in index.est_calque:
        if index.types[calque] == "compréhension" and index.attributs[calque].get("sorte") != "générateur" \
                and nom in index.denotations.get(calque, {}) and fonction in index.chemin_de_calques(calque):
            return True
    return False


def index_du_fichier(chemin: str, source: bytes) -> Index:
    """L'index d'un seul fichier réanalysé (ses imports vers les autres fichiers deviennent externes : sans effet sur sa portée)."""
    from code_python.analyseur import analyser_sources
    return Index(analyser_sources({chemin: source}, modules=chemin.split("/")[0]).operations())


def partition(index: Index, chemin: str) -> list[int]:
    """Les occurrences du fichier dans l'ordre du texte, chacune remplacée par le rang de première apparition de son symbole : deux
    analyses rangent les occurrences dans les mêmes symboles si et seulement si leurs partitions sont égales.

    Exemple : `a = 1; b = a; a = b` → occurrences a, b, a, a, b → [0, 1, 0, 0, 1].
    """
    fichier = index.fichier_par_chemin(chemin)
    noms = sorted((n for n, t in index.types.items() if t == "nom" and index.etendues.get(n, (None,))[0] == fichier),
                  key=lambda n: index.etendues[n][1])
    rangs: dict = {}
    sortie = []
    for n in noms:
        cible = tuple(index.sortants.get(n, {}).get("référence", [])) or ("non résolu", index.attributs[n]["nom"])
        if len(cible) == 1 and index.types.get(cible[0]) == "natif":
            cible = ("natif", index.attributs[cible[0]]["nom"])
        sortie.append(rangs.setdefault(cible, len(rangs)))
    return sortie


def renommages_au_hasard(index: Index, nombre: int, graine: int = GRAINE) -> dict:
    """`nombre` variables locales de fonction, tirées au hasard (graine notée), renommées une par une.

    Pour chacune : seules ses occurrences changent ? le fichier se compile ? le programme compilé est-il le même, renommé dans sa
    portée seulement ?
    """
    from code_python.verifier import VerificationDePortee
    candidates = sorted(s for s, t in index.types.items() if t == "variable" and not index.attributs[s].get("implicite")
                        and index.types.get(index.calque_de.get(s)) == "fonction" and occurrences(index, s))
    tirees = random.Random(graine).sample(candidates, min(nombre, len(candidates)))
    bilan = {"candidates": len(candidates), "tirees": len(tirees), "graine": graine, "octets_justes": 0, "compile": 0,
             "meme_programme": 0, "masques_par_une_comprehension": 0, "meme_partition": 0, "echecs": []}
    qualifies: dict[int, VerificationDePortee] = {}
    for symbole in tirees:
        fichier = index.fichier_de(symbole)
        chemin = index.attributs[fichier]["chemin"]
        avant = index.textes[fichier]
        ancien = index.attributs[symbole]["nom"]
        nouveau = "renomme_" + ancien           # jamais « __x » : dans une classe, Python le transformerait en « _Classe__x »
        while nouveau.encode() in avant:
            nouveau += "_"
        modification = [{"op": "renommer", "noeud": symbole, "etiquette": nouveau}]
        apres = appliquer(index, fichier, modification)
        cas = f"{chemin} {index.noms_de_calque[index.calque_de[symbole]]}.{ancien}"
        if seuls_les_octets_concernes(avant, apres, plages_permises(index, modification)) == []:
            bilan["octets_justes"] += 1
        else:
            bilan["echecs"].append(f"{cas} : octets hors des occurrences")
        try:
            code_apres = compile(apres, chemin, "exec", dont_inherit=True)
            bilan["compile"] += 1
        except SyntaxError as erreur:
            bilan["echecs"].append(f"{cas} : ne se compile plus ({erreur})")
            continue
        if partition(index_du_fichier(chemin, apres), chemin) == partition(index, chemin):
            bilan["meme_partition"] += 1
        else:
            bilan["echecs"].append(f"{cas} : la réanalyse ne range plus les occurrences dans les mêmes symboles")
        if masque_par_une_comprehension(index, symbole):
            bilan["masques_par_une_comprehension"] += 1
            continue
        if fichier not in qualifies:
            qualifies[fichier] = VerificationDePortee(index, fichier)
        portee = qualifies[fichier].qualifie(index.calque_de[symbole])
        difference = meme_programme(compile(avant, chemin, "exec", dont_inherit=True), code_apres, ancien, nouveau, portee)
        if difference is None:
            bilan["meme_programme"] += 1
        else:
            bilan["echecs"].append(f"{cas} : programme différent ({difference})")
    return bilan


def main() -> None:
    parser = argparse.ArgumentParser(description="modifications par les opérations, essayées dans une copie de poc/")
    parser.add_argument("--operations", type=Path, default=SORTIE / "cortex-poc")
    parser.add_argument("--temporaire", type=Path, default=Path(tempfile.gettempdir()))
    parser.add_argument("--renommages", type=int, default=500)
    arguments = parser.parse_args()
    if not (arguments.operations / "_projet.jsonl").exists():
        Projet("cortex-poc").analyser().ecrire(arguments.operations)
    index = Index(lire_dossier(arguments.operations))
    rapport = {"demonstrations": demonstrations(index, arguments.temporaire),
               "renommages_au_hasard": renommages_au_hasard(index, arguments.renommages)}
    (arguments.operations.parent / "modifications.json").write_text(json.dumps(rapport, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(rapport, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
