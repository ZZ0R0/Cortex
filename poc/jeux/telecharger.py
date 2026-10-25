"""Télécharge un jeu de données par son nom, avec reprise, et écrit son manifeste.

À quoi ça sert : la phase 0 du plan (PLAN-INTELLECT §7.2). Un jeu arrive dans `poc/data/jeux/<nom>/`, accompagné d'un
`MANIFEST.json` qui dit d'où il vient (source, version), sous quelle licence, sa taille, et la somme de contrôle SHA-256 de
chaque fichier. `verifier.py` relit ce manifeste.

Exemple :
    .venv/bin/python poc/jeux/telecharger.py 2wiki wikipedia-simple
    → poc/data/jeux/2wiki/{train.json, dev.json, test.json, …, MANIFEST.json}
    → poc/data/jeux/wikipedia-simple/20231101.simple/train-00000-of-00001.parquet + MANIFEST.json

Ce qu'il fait : pour chaque nom, lit le catalogue (`catalogue_jeux.py`), vérifie la place disque, télécharge (Hugging Face :
`snapshot_download`, qui reprend tout seul ; HTTP : par morceaux avec l'en-tête `Range`, dans un fichier `.part` renommé à
la fin), décompresse les archives zip, calcule les sommes, écrit le manifeste. Relancer un téléchargement fini ne refait rien :
le manifeste existe et toutes les sommes sont bonnes.

Options : `--dossier` (défaut `poc/data/jeux`), `--forcer` (ignore le manifeste existant), `--marge-go` (place disque à laisser
libre après téléchargement, défaut 20).
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import shutil
import sys
import tarfile
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # pour trouver catalogue_jeux, lancé d'où qu'on veuille
from catalogue_jeux import JEUX  # noqa: E402

DOSSIER_PAR_DEFAUT = Path(__file__).resolve().parents[1] / "data" / "jeux"
MORCEAU = 8 << 20  # 8 Mio par lecture HTTP


def sha256_fichier(chemin: Path) -> str:
    """La somme SHA-256 d'un fichier, lu par morceaux (un fichier de 11 Go ne tient pas en mémoire d'un coup).

    Exemple : `sha256_fichier(Path("train.json"))` → "3f2a…" (64 caractères hexadécimaux).
    """
    h = hashlib.sha256()
    with open(chemin, "rb") as f:
        for bloc in iter(lambda: f.read(MORCEAU), b""):
            h.update(bloc)
    return h.hexdigest()


def fichiers_de(dossier: Path) -> list[Path]:
    """Tous les fichiers d'un dossier, récursivement, sauf le manifeste, les `.part` et le cache de Hugging Face, triés.

    Exemple : pour `poc/data/jeux/2wiki/`, les trois `.json` et `id_aliases.json`, mais pas `MANIFEST.json`.
    """
    return sorted(
        p for p in dossier.rglob("*")
        if p.is_file() and p.name != "MANIFEST.json" and not p.name.endswith(".part") and ".cache" not in p.parts
    )


def verifier_place(dossier: Path, octets_attendus: int, marge_go: float) -> None:
    """Refuse de commencer si le disque n'aurait plus `marge_go` Go libres une fois le jeu téléchargé.

    Exemple : 199 Go libres, 11,6 Go attendus, marge 20 → d'accord ; 25 Go libres, 11,6 attendus → refus, parce qu'il
    resterait 13,4 Go, moins que la marge. Le serveur est plein à 89 % (CLAUDE.md) : cette garde évite de le remplir.
    """
    dossier.mkdir(parents=True, exist_ok=True)
    libre = shutil.disk_usage(dossier).free
    if libre - octets_attendus < marge_go * 1e9:
        raise SystemExit(
            f"pas assez de place : {libre / 1e9:.1f} Go libres, {octets_attendus / 1e9:.1f} Go attendus, "
            f"il faut garder {marge_go:.0f} Go de marge (--marge-go pour changer)"
        )


def manifeste_est_complet(dossier: Path) -> bool:
    """Vrai si le manifeste existe et que chaque fichier qu'il liste est là, avec la bonne taille (les sommes, c'est `verifier.py`).

    Exemple : après un téléchargement fini, vrai ; si un fichier a été supprimé, faux, et `telecharger` reprend.
    """
    chemin = dossier / "MANIFEST.json"
    if not chemin.exists():
        return False
    manifeste = json.loads(chemin.read_text(encoding="utf-8"))
    for f in manifeste.get("fichiers", []):
        p = dossier / f["chemin"]
        if not p.exists() or p.stat().st_size != f["octets"]:
            return False
    return True


def telecharger_http(url: str, destination: Path) -> None:
    """Télécharge un fichier par HTTP, avec reprise : ce qui est déjà dans `destination.part` n'est pas redemandé.

    Exemple : un zip de 700 Mo coupé à 300 Mo ; à la relance, l'en-tête `Range: bytes=300000000-` fait reprendre à 300 Mo ;
    si le serveur ignore `Range` (réponse 200 au lieu de 206), on repart de zéro. À la fin, `.part` est renommé.
    """
    import requests

    partiel = destination.with_name(destination.name + ".part")
    deja = partiel.stat().st_size if partiel.exists() else 0
    entetes = {"Range": f"bytes={deja}-"} if deja else {}
    with requests.get(url, headers=entetes, stream=True, timeout=60, allow_redirects=True) as reponse:
        if reponse.status_code == 416:  # le fichier partiel est déjà complet
            partiel.rename(destination)
            return
        reponse.raise_for_status()
        mode = "ab" if (deja and reponse.status_code == 206) else "wb"
        if mode == "wb":
            deja = 0
        total = int(reponse.headers.get("Content-Length", 0)) + deja
        with open(partiel, mode) as f:
            for bloc in reponse.iter_content(chunk_size=MORCEAU):
                f.write(bloc)
                deja += len(bloc)
                if total:
                    print(f"\r      {deja / 1e6:,.0f} / {total / 1e6:,.0f} Mo", end="", file=sys.stderr)
    print(file=sys.stderr)
    partiel.rename(destination)


def taille_http(url: str) -> int:
    """La taille annoncée par le serveur (en-tête Content-Length), 0 s'il ne la donne pas."""
    import requests

    try:
        with requests.get(url, stream=True, timeout=60, allow_redirects=True) as r:
            return int(r.headers.get("Content-Length", 0))
    except requests.RequestException:
        return 0


def telecharger_huggingface(depot: str, motifs: list[str], dossier: Path) -> str:
    """Télécharge les fichiers d'un dépôt Hugging Face qui suivent les motifs ; rend la révision (le commit) téléchargée.

    Exemple : `telecharger_huggingface("wikimedia/wikipedia", ["20231101.simple/*"], dossier)` → un fichier parquet dans
    `dossier/20231101.simple/`, et la révision "b04c8d1…". La reprise est celle de `snapshot_download` : un fichier déjà
    complet n'est pas retéléchargé.
    """
    from huggingface_hub import HfApi, snapshot_download

    snapshot_download(repo_id=depot, repo_type="dataset", allow_patterns=motifs, local_dir=dossier)
    return HfApi().dataset_info(depot).sha or "inconnue"


def taille_huggingface(depot: str, motifs: list[str]) -> int:
    """La somme des tailles des fichiers qui suivent les motifs, d'après l'API de Hugging Face."""
    import fnmatch

    from huggingface_hub import HfApi

    total = 0
    for f in HfApi().list_repo_tree(depot, repo_type="dataset", recursive=True):
        chemin = getattr(f, "path", "")
        taille = getattr(f, "size", None)
        if taille and any(fnmatch.fnmatch(chemin, m) for m in motifs):
            total += taille
    return total


def decompresser(archive: Path, dossier: Path) -> None:
    """Extrait une archive zip ou tar (`.tgz`, `.tar.gz`, `.tar`) dans le dossier, à plat (sans le dossier racine de
    l'archive), puis la supprime.

    Exemple : `data_ids_april7.zip` contient `data_ids_april7/train.json` → `dossier/train.json` ;
    `SimpleQuestions_v2.tgz` contient `SimpleQuestions_v2/annotated_fb_data_train.txt` → `dossier/annotated_fb_data_train.txt`.
    """
    if archive.name.endswith((".tgz", ".tar.gz", ".tar")):
        with tarfile.open(archive) as t:
            for membre in t:
                if not membre.isfile() or "__MACOSX" in membre.name or Path(membre.name).name.startswith("._"):
                    continue
                src = t.extractfile(membre)
                if src is None:
                    continue
                with src, open(dossier / Path(membre.name).name, "wb") as dst:
                    shutil.copyfileobj(src, dst, MORCEAU)
        archive.unlink()
        return
    with zipfile.ZipFile(archive) as z:
        for membre in z.infolist():
            if membre.is_dir() or "__MACOSX" in membre.filename:
                continue
            nom = Path(membre.filename).name
            with z.open(membre) as src, open(dossier / nom, "wb") as dst:
                shutil.copyfileobj(src, dst, MORCEAU)
    archive.unlink()


def supprimer_inutiles(jeu: dict, dossier: Path) -> list[Path]:
    """Supprime, après extraction, les fichiers de l'archive dont le catalogue dit qu'on n'en veut pas (`supprimer` : des motifs).

    Exemple : SimpleQuestions_v2.tgz contient les sous-graphes Freebase `freebase-FB2M.txt` (0,9 Go) et `freebase-FB5M.txt`
    (2,4 Go), des identifiants sans libellé, inutiles pour nous ; `"supprimer": ["freebase-FB*.txt"]` les retire, et le
    manifeste ne les liste pas. Rend les fichiers supprimés.
    """
    supprimes: list[Path] = []
    for motif in jeu.get("supprimer", []):
        for p in dossier.glob(motif):
            if p.is_file():
                p.unlink()
                supprimes.append(p)
    return supprimes


def ecrire_manifeste(nom: str, jeu: dict, dossier: Path, version: str) -> dict:
    """Écrit `MANIFEST.json` : la source, la version, la licence, chaque fichier avec sa taille et sa somme, le total, la date.

    Exemple : pour wikipedia-simple, un fichier de 156 885 218 octets, sa somme, `"version": "<commit Hugging Face>"`.
    """
    fichiers = [
        {"chemin": str(p.relative_to(dossier)), "octets": p.stat().st_size, "sha256": sha256_fichier(p)}
        for p in fichiers_de(dossier)
    ]
    manifeste = {
        "nom": nom,
        "source": jeu["source"],
        "origine": jeu.get("depot") or jeu.get("url"),
        "version": version,
        "licence": jeu["licence"],
        "description": jeu["description"],
        "compte": jeu["compte"],
        "fichiers_comptes": jeu.get("fichiers_comptes"),
        "attendu": jeu.get("attendu"),
        "fichiers": fichiers,
        "total_octets": sum(f["octets"] for f in fichiers),
        "telecharge_le": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
    }
    (dossier / "MANIFEST.json").write_text(json.dumps(manifeste, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifeste


def telecharger(nom: str, racine: Path, forcer: bool = False, marge_go: float = 20.0, catalogue: dict = JEUX) -> dict:
    """Télécharge un jeu et rend son manifeste. Ne refait rien si le manifeste est complet (sauf `forcer`)."""
    if nom not in catalogue:
        raise SystemExit(f"jeu inconnu : {nom!r} ; connus : {', '.join(sorted(catalogue))}")
    jeu = catalogue[nom]
    dossier = racine / nom
    if not forcer and manifeste_est_complet(dossier):
        print(f"{nom} : déjà téléchargé (manifeste complet)")
        return json.loads((dossier / "MANIFEST.json").read_text(encoding="utf-8"))
    print(f"{nom} : {jeu['description']}")
    if jeu["source"] == "huggingface":
        verifier_place(dossier, taille_huggingface(jeu["depot"], jeu["motifs"]), marge_go)
        version = telecharger_huggingface(jeu["depot"], jeu["motifs"], dossier)
    elif jeu["source"] == "http":
        verifier_place(dossier, taille_http(jeu["url"]) * (2 if jeu.get("decompresser") else 1), marge_go)
        destination = dossier / jeu["fichier"]
        if not destination.exists() and not (jeu.get("decompresser") and fichiers_de(dossier)):
            telecharger_http(jeu["url"], destination)
        if jeu.get("decompresser") and destination.exists():
            decompresser(destination, dossier)
        supprimer_inutiles(jeu, dossier)
        version = jeu["url"]
    else:
        raise SystemExit(f"source inconnue : {jeu['source']}")
    manifeste = ecrire_manifeste(nom, jeu, dossier, version)
    print(f"{nom} : {len(manifeste['fichiers'])} fichier(s), {manifeste['total_octets'] / 1e6:,.0f} Mo → {dossier}")
    return manifeste


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("noms", nargs="+", help=f"un ou plusieurs jeux : {', '.join(sorted(JEUX))}")
    p.add_argument("--dossier", type=Path, default=DOSSIER_PAR_DEFAUT, help="où ranger les jeux (défaut : poc/data/jeux)")
    p.add_argument("--forcer", action="store_true", help="retélécharger même si le manifeste est complet")
    p.add_argument("--marge-go", type=float, default=20.0, help="place disque à garder libre après téléchargement (Go)")
    args = p.parse_args(argv)
    for nom in args.noms:
        telecharger(nom, args.dossier, args.forcer, args.marge_go)


if __name__ == "__main__":
    main()
