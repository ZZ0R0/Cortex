"""Le sens du rendu par les seules opérations (PLAN-AGENT §11.10) : chaque fichier modifié, rejoué par ses opérations sans aucun texte,
relu par `ast` et comparé au texte d'après.

À quoi ça sert : le niveau « règles » du jeu de modifications (`jeu_operations.py`) ne dit que « identique octet pour octet ou non ». Ici
on range les autres : **même sens** (même arbre `ast` : seule la mise en forme diffère), **erreur de syntaxe** (le texte rendu ne se
relit pas), **autre sens** (il se relit, mais c'est un autre programme). Pour les deux derniers, la première ligne qui diffère est
gardée, et une classe lui est donnée (`classer`) : f-string, nom lié deux fois, nœud de mise en forme, coupure de ligne…

Exemple : `x = f"{a!r}"` → `x = f"{a!r} {b}"` ; si le gabarit écrivait `f"{a}"` sans le `!r`, le rendu se relit mais `ast` voit une
autre conversion : « autre sens », classe « f-string ».

Sorties : `data/jeux/code/sens_<source>.jsonl` (une ligne par fichier qui n'est pas « identique » : sa catégorie, sa classe, la ligne
d'après et la ligne rendue) et `data/jeux/code/sens_<source>.resume.json`.
Lancement : `cd poc && ../.venv/bin/python -m code_python.sens_du_rendu --source commitpackft --processus 20`.
"""

from __future__ import annotations

import argparse
import ast
import json
import multiprocessing
import time
import warnings
from collections import Counter

from code_python.differences import Executeur, Modification, apparier, base_d_avant, operations, premier_ecart
from code_python.jeu_operations import JEUX, _module, paquets_commitpackft, paquets_git


def rendu_par_les_seules_operations(tk, modification: Modification) -> tuple[str, list[dict]]:
    """Le texte que takalaya rend quand la version reçoit les seules opérations (aucun `texte`), et ces opérations."""
    t, fichier, avant, apres, v3 = base_d_avant(tk, modification.chemin, modification.avant, modification.apres, modification.style)
    ops = operations(avant, apres, apparier(avant, apres), v3)
    version = t.m.open_version(fichier)
    try:
        Executeur(t, version).appliquer(ops)
        return t.m.render_source(fichier, version), ops
    finally:
        t.m.drop_version(version)


def lignes_autour(texte: str, octet: int) -> str:
    """La ligne du texte qui contient l'octet `octet`, avec la précédente et la suivante."""
    donnees = texte.encode("utf-8")
    debut = donnees.rfind(b"\n", 0, max(0, donnees.rfind(b"\n", 0, octet))) + 1
    fin = donnees.find(b"\n", octet)
    fin = len(donnees) if fin < 0 else (donnees.find(b"\n", fin + 1) if donnees.find(b"\n", fin + 1) >= 0 else len(donnees))
    return donnees[debut:fin].decode("utf-8", "replace")


def classer(apres: str, rendu: str, ops: list[dict]) -> str:
    """La classe d'un rendu faux, lue sur la ligne qui diffère et sur les opérations.

    Exemple : la ligne d'après contient `f"` et la ligne rendue aussi, différente → « f-string » ; deux `nom_importé` neufs du même
    nom → « nom lié deux fois ».
    """
    position = premier_ecart(rendu, apres)
    ligne_apres, ligne_rendue = lignes_autour(apres, position), lignes_autour(rendu, position)
    fstring = any(p in ligne_apres for p in ('f"', "f'", 'rf"', "fr'", "F\"", "F'", "rf'", 'fr"', "Rf", "fR"))
    if fstring:
        return "f-string"
    if any(o["op"] == "créer" and o["type"] in ("ligne_vide", "commentaire", "commentaire_de_fin") for o in ops) \
            and (ligne_rendue.strip().startswith("#") or ligne_apres.strip().startswith("#") or not ligne_rendue.strip()):
        return "nœud de mise en forme"
    if any(o["op"] == "déplacer" for o in ops):
        return "calque déplacé"
    if '"""' in ligne_apres or "'''" in ligne_apres or "\\\n" in ligne_apres:
        return "chaîne sur plusieurs lignes ou ligne continuée"
    return "autre"


def mesurer(paquet: dict) -> dict:
    """Un fichier modifié → sa catégorie (identique, même sens, erreur de syntaxe, autre sens, non analysable, erreur) et, si le rendu
    est faux, sa classe et ses lignes."""
    meta = {k: paquet[k] for k in ("source", "chemin", "numero", "sha", "depot") if k in paquet}
    try:
        rendu, ops = rendu_par_les_seules_operations(_module(), Modification(paquet["chemin"], paquet["avant"], paquet["apres"],
                                                                             style=paquet.get("style")))
    except SyntaxError:
        return {**meta, "catégorie": "non analysable"}
    except Exception as erreur:  # noqa: BLE001 — un refus de takalaya est un résultat, compté
        return {**meta, "catégorie": "erreur", "erreur": f"{type(erreur).__name__}: {str(erreur)[:200]}"}
    if rendu == paquet["apres"]:
        return {**meta, "catégorie": "identique"}
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            arbre_rendu = ast.dump(ast.parse(rendu.encode("utf-8")))      # en octets : la marque U+FEFF admise
        except SyntaxError as erreur:
            return {**meta, "catégorie": "erreur de syntaxe", "classe": classer(paquet["apres"], rendu, ops),
                    "erreur": str(erreur)[:200], **_lignes(paquet["apres"], rendu)}
        if arbre_rendu == ast.dump(ast.parse(paquet["apres"].encode("utf-8"))):
            return {**meta, "catégorie": "même sens"}
    return {**meta, "catégorie": "autre sens", "classe": classer(paquet["apres"], rendu, ops), **_lignes(paquet["apres"], rendu)}


def _lignes(apres: str, rendu: str) -> dict:
    position = premier_ecart(rendu, apres)
    return {"ligne d'après": lignes_autour(apres, position), "ligne rendue": lignes_autour(rendu, position)}


def main() -> None:
    parser = argparse.ArgumentParser(description="le sens du rendu par les seules opérations")
    parser.add_argument("--source", choices=["git", "commitpackft"], default="commitpackft")
    parser.add_argument("--processus", type=int, default=20)
    parser.add_argument("--limite", type=int, default=0)
    parser.add_argument("--style", default=None)
    parser.add_argument("--suffixe", default="", help="ajouté au nom des sorties (une mesure « avant » gardée à côté)")
    arguments = parser.parse_args()
    debut = time.time()
    paquets = paquets_git() if arguments.source == "git" else paquets_commitpackft()[0]
    if arguments.limite:
        paquets = paquets[:arguments.limite]
    for paquet in paquets:
        paquet["style"] = arguments.style
    with multiprocessing.get_context("fork").Pool(arguments.processus, maxtasksperchild=200) as pool:
        resultats = list(pool.imap(mesurer, paquets, chunksize=4))
    nom = f"sens_{arguments.source}{'.' + arguments.style if arguments.style else ''}{arguments.suffixe}"
    with (JEUX / f"{nom}.jsonl").open("w", encoding="utf-8") as f:
        for r in resultats:
            if r["catégorie"] != "identique":
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    categories = Counter(r["catégorie"] for r in resultats)
    classes = {c: dict(Counter(r["classe"] for r in resultats if r["catégorie"] == c).most_common())
               for c in ("erreur de syntaxe", "autre sens")}
    resume = {"source": arguments.source, "style": arguments.style or "unparse", "fichiers": len(resultats),
              "catégories": dict(categories.most_common()), "classes": classes, "secondes": round(time.time() - debut, 1)}
    (JEUX / f"{nom}.resume.json").write_text(json.dumps(resume, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(resume, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
