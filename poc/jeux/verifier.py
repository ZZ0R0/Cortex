"""Relit le manifeste de chaque jeu téléchargé, vérifie les fichiers et compte les exemples.

À quoi ça sert : savoir ce qu'on a vraiment sur le disque avant d'ingérer ou de mesurer. La phase 0 est finie quand
`verifier.py` affiche 192 606 questions pour 2wiki et environ 250 000 articles pour wikipedia-simple (PLAN-INTELLECT §7.2).

Exemple :
    .venv/bin/python poc/jeux/verifier.py
    2wiki              3 fichiers comptés      192 606 exemples   (attendu ≥ 192 606)   licence : Apache-2.0 …
    wikipedia-simple   1 fichier parquet       241 787 exemples   (attendu ≥ 240 000)   licence : CC BY-SA 3.0 …

Ce qu'il fait : pour chaque dossier de `poc/data/jeux/` qui a un `MANIFEST.json` (ou pour les noms donnés) : vérifie que
chaque fichier listé existe avec la bonne taille ; avec `--sommes`, recalcule aussi les SHA-256 (lent : 11 Go à lire pour
Wikipédia anglais) ; compte les exemples selon la méthode du manifeste (« parquet » : les lignes dans les métadonnées des
fichiers parquet, sans charger les données ; « json-liste » : la longueur des listes JSON ; « jsonl » : les lignes ;
« tsv » : les lignes moins l'en-tête ; « lignes » : les lignes non vides des `fichiers_comptes`) ;
affiche une ligne par jeu. Rend un code de sortie non nul si un fichier manque, si une somme est fausse, ou si le compte est
sous l'attendu.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # pour trouver telecharger, lancé d'où qu'on veuille
from telecharger import DOSSIER_PAR_DEFAUT, sha256_fichier  # noqa: E402


def compter_parquet(fichiers: list[Path]) -> int:
    """Le nombre de lignes de fichiers parquet, lu dans leurs métadonnées (quelques kilo-octets par fichier, pas les données).

    Exemple : `train-00000-of-00001.parquet` de Wikipédia simplifié → 241 787.
    """
    import pyarrow.parquet as pq

    return sum(pq.ParquetFile(f).metadata.num_rows for f in fichiers if f.suffix == ".parquet")


def compter_json_liste(fichiers: list[Path]) -> int:
    """La longueur totale des listes JSON (un fichier = une liste d'exemples).

    Exemple : `train.json` (167 454) + `dev.json` (12 576) + `test.json` (12 576) de 2wiki → 192 606.
    """
    total = 0
    for f in fichiers:
        with open(f, encoding="utf-8") as fh:
            contenu = json.load(fh)
        if not isinstance(contenu, list):
            raise ValueError(f"{f} : attendu une liste JSON, trouvé {type(contenu).__name__}")
        total += len(contenu)
    return total


def compter_jsonl(fichiers: list[Path]) -> int:
    """Le nombre de lignes non vides des fichiers `.jsonl` (une ligne = un exemple)."""
    total = 0
    for f in fichiers:
        if f.suffix == ".jsonl":
            with open(f, "rb") as fh:
                total += sum(1 for ligne in fh if ligne.strip())
    return total


def compter_lignes(fichiers: list[Path], entete: bool = False) -> int:
    """Le nombre de lignes non vides de fichiers texte (une ligne = un exemple), moins une ligne d'en-tête par fichier si `entete`.

    Exemple : les trois `annotated_fb_data_*.txt` de SimpleQuestions (75 910 + 10 845 + 21 687) → 108 442 ; `test.tsv` de
    PopQA (14 268 lignes dont l'en-tête `id\tsubj\t…`), avec `entete=True` → 14 267.
    """
    total = 0
    for f in fichiers:
        with open(f, "rb") as fh:
            n = sum(1 for ligne in fh if ligne.strip())
        total += max(0, n - 1) if entete else n
    return total


def compter(manifeste: dict, dossier: Path) -> int:
    """Compte les exemples d'un jeu selon la méthode de son manifeste."""
    tous = [dossier / f["chemin"] for f in manifeste["fichiers"]]
    methode = manifeste["compte"]
    noms = set(manifeste.get("fichiers_comptes") or [])
    choisis = [p for p in tous if not noms or p.name in noms]
    if methode == "parquet":
        return compter_parquet(tous)
    if methode == "json-liste":
        return compter_json_liste(choisis)
    if methode == "jsonl":
        return compter_jsonl(tous)
    if methode == "tsv":
        return compter_lignes([p for p in choisis if p.suffix in (".tsv", ".csv", ".txt")], entete=True)
    if methode == "lignes":
        return compter_lignes(choisis)
    if methode == "aucun":  # un dump (Wikidata : ~8 milliards de triplets) : pas d'exemples à compter, les sommes suffisent
        return 0
    raise ValueError(f"méthode de comptage inconnue : {methode}")


def verifier(dossier: Path, sommes: bool = False) -> tuple[int, list[str]]:
    """Vérifie un jeu : rend (nombre d'exemples, liste des problèmes). Une liste vide = tout va bien."""
    problemes: list[str] = []
    manifeste = json.loads((dossier / "MANIFEST.json").read_text(encoding="utf-8"))
    for f in manifeste["fichiers"]:
        p = dossier / f["chemin"]
        if not p.exists():
            problemes.append(f"fichier manquant : {f['chemin']}")
        elif p.stat().st_size != f["octets"]:
            problemes.append(f"taille différente : {f['chemin']} ({p.stat().st_size} au lieu de {f['octets']})")
        elif sommes and sha256_fichier(p) != f["sha256"]:
            problemes.append(f"somme SHA-256 différente : {f['chemin']}")
    nombre = compter(manifeste, dossier) if not problemes else 0
    attendu = manifeste.get("attendu")
    if attendu and nombre < attendu:
        problemes.append(f"{nombre:,} exemples, attendu au moins {attendu:,}")
    return nombre, problemes


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("noms", nargs="*", help="les jeux à vérifier (défaut : tous ceux qui ont un manifeste)")
    p.add_argument("--dossier", type=Path, default=DOSSIER_PAR_DEFAUT)
    p.add_argument("--sommes", action="store_true", help="recalculer les SHA-256 (lent sur les gros jeux)")
    args = p.parse_args(argv)
    dossiers = [args.dossier / n for n in args.noms] if args.noms else sorted(
        d for d in args.dossier.iterdir() if (d / "MANIFEST.json").exists()
    ) if args.dossier.exists() else []
    if not dossiers:
        print(f"aucun jeu avec manifeste dans {args.dossier}")
        return 1
    code = 0
    for d in dossiers:
        if not (d / "MANIFEST.json").exists():
            print(f"{d.name:<18} pas de manifeste")
            code = 1
            continue
        manifeste = json.loads((d / "MANIFEST.json").read_text(encoding="utf-8"))
        nombre, problemes = verifier(d, args.sommes)
        attendu = manifeste.get("attendu")
        etat = "ok" if not problemes else "PROBLÈME"
        print(f"{d.name:<18} {len(manifeste['fichiers']):>3} fichier(s) {manifeste['total_octets'] / 1e6:>10,.0f} Mo "
              f"{nombre:>12,} exemples (attendu ≥ {attendu or 0:,}) {etat} — licence : {manifeste['licence']}")
        for pb in problemes:
            print(f"      {pb}")
            code = 1
    return code


if __name__ == "__main__":
    sys.exit(main())
