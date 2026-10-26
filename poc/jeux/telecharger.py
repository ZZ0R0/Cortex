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
# Wikimedia répond 403 à l'agent par défaut de `requests` (règle : un User-Agent qui dit qui on est et comment joindre)
ENTETES = {"User-Agent": "Cortex-POC/0.1 (recherche ; robinfelez@gmail.com) python-requests"}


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
    with requests.get(url, headers={**ENTETES, **entetes}, stream=True, timeout=60, allow_redirects=True) as reponse:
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


def morceaux_a_faire(octets_total: int, taille_morceau: int, faits: set[int]) -> list[tuple[int, int, int]]:
    """Les morceaux d'un fichier qui restent à télécharger : (numéro, premier octet, dernier octet inclus).

    Exemple : un fichier de 300 octets, morceaux de 128, morceau 1 déjà fait → [(0, 0, 127), (2, 256, 299)].
    """
    morceaux = []
    for numero, debut in enumerate(range(0, octets_total, taille_morceau)):
        if numero not in faits:
            morceaux.append((numero, debut, min(debut + taille_morceau, octets_total) - 1))
    return morceaux


def telecharger_http_par_morceaux(urls: list[str], destination: Path, octets_total: int, connexions: int = 8,
                                  taille_morceau: int = 128 << 20) -> None:
    """Télécharge un gros fichier en plusieurs connexions à la fois, par morceaux, sur plusieurs miroirs, avec reprise.

    À quoi ça sert : le dump Wikidata « truthy » fait 43,6 Go ; une seule connexion au serveur de Wikimedia donne 3,8 Mo/s
    (3 h 10), le miroir accum.se 8 Mo/s par connexion, et six connexions ensemble ~20 Mo/s (mesuré le 26 octobre 2026).

    Exemple : `telecharger_http_par_morceaux([miroir, wikimedia], Path("latest-truthy.nt.bz2"), 43_585_365_041, 8)` →
    325 morceaux de 128 Mio ; la connexion k prend ses morceaux au miroir `urls[k % len(urls)]` (au suivant si une erreur).

    Ce qu'elle fait : crée `destination.part` à la taille finale (fichier creux : la place n'est prise qu'à l'écriture),
    écrit chaque morceau à sa place (`os.pwrite`), note les morceaux finis dans `destination.part.morceaux` (un numéro par
    ligne) ; à la relance, les morceaux notés sont sautés. Un morceau dont la taille reçue n'est pas la bonne est refait.
    À la fin, `.part` est renommé.
    """
    import os
    import queue
    import threading
    import time

    import requests

    partiel = destination.with_name(destination.name + ".part")
    journal = destination.with_name(destination.name + ".part.morceaux")
    with open(partiel, "ab") as f:
        if f.tell() < octets_total:
            f.truncate(octets_total)
    faits = {int(l) for l in journal.read_text().split()} if journal.exists() else set()
    file_attente: queue.Queue = queue.Queue()
    for m in morceaux_a_faire(octets_total, taille_morceau, faits):
        file_attente.put(m)
    verrou = threading.Lock()
    recus = [0]
    debut_horloge = time.time()
    descripteur = os.open(partiel, os.O_WRONLY)

    def ouvrier(rang: int) -> None:
        essais = 0
        while True:
            try:
                numero, premier, dernier = file_attente.get_nowait()
            except queue.Empty:
                return
            url = urls[(rang + essais) % len(urls)]
            try:
                position = premier
                with requests.get(url, headers={**ENTETES, "Range": f"bytes={premier}-{dernier}"}, stream=True, timeout=60) as r:
                    if r.status_code != 206:
                        raise IOError(f"réponse {r.status_code} au lieu de 206")
                    for bloc in r.iter_content(chunk_size=1 << 20):
                        os.pwrite(descripteur, bloc, position)
                        position += len(bloc)
                        with verrou:
                            recus[0] += len(bloc)
                if position != dernier + 1:
                    raise IOError(f"morceau {numero} incomplet : {position - premier} octets sur {dernier + 1 - premier}")
                with verrou, open(journal, "a") as j:
                    j.write(f"{numero}\n")
                essais = 0
            except Exception as erreur:  # noqa: BLE001 — réseau : on remet le morceau et on change de miroir
                print(f"\n      connexion {rang}, morceau {numero} : {erreur} ; on recommence", file=sys.stderr)
                file_attente.put((numero, premier, dernier))
                essais += 1
                time.sleep(min(60, 5 * essais))

    fils = [threading.Thread(target=ouvrier, args=(k,), daemon=True) for k in range(connexions)]
    for t in fils:
        t.start()
    while any(t.is_alive() for t in fils):
        time.sleep(30)
        with verrou:
            vitesse = recus[0] / max(1.0, time.time() - debut_horloge)
            fini = len(journal.read_text().split()) if journal.exists() else 0
        print(f"      {fini} morceaux finis, {recus[0] / 1e9:,.1f} Go reçus cette fois, {vitesse / 1e6:,.1f} Mo/s",
              file=sys.stderr, flush=True)
    os.close(descripteur)
    reste = morceaux_a_faire(octets_total, taille_morceau, {int(l) for l in journal.read_text().split()})
    if reste:
        raise SystemExit(f"{len(reste)} morceaux manquent encore : relancer pour reprendre")
    partiel.rename(destination)
    journal.unlink()


def sha1_fichier(chemin: Path) -> str:
    """La somme SHA-1 d'un fichier (Wikimedia publie des SHA-1 et des MD5 de ses dumps, pas de SHA-256)."""
    h = hashlib.sha1()
    with open(chemin, "rb") as f:
        for bloc in iter(lambda: f.read(MORCEAU), b""):
            h.update(bloc)
    return h.hexdigest()


def telecharger_fichiers_http(jeu: dict, dossier: Path) -> None:
    """Télécharge chaque fichier de `jeu["fichiers_http"]` (plusieurs fichiers, plusieurs miroirs, morceaux en parallèle),
    et vérifie la somme SHA-1 publiée par Wikimedia quand le catalogue la donne.

    Exemple : le jeu « wikidata » → les trois tables de Wikipédia anglais (`page`, `page_props`, `redirect`), puis
    `latest-truthy.nt.bz2` (43,6 Go, 8 connexions, SHA-1 159a2ed3…). Un fichier déjà là, à la bonne taille, n'est pas
    retéléchargé.
    """
    for fichier in jeu["fichiers_http"]:
        destination = dossier / fichier["fichier"]
        total = taille_http(fichier["urls"][0])
        if not total:
            raise SystemExit(f"{fichier['urls'][0]} : pas de taille annoncée (serveur injoignable ou refus)")
        if destination.exists() and destination.stat().st_size == total:
            continue
        print(f"   {fichier['fichier']} : {total / 1e9:,.1f} Go, {fichier.get('connexions', 1)} connexion(s)")
        telecharger_http_par_morceaux(fichier["urls"], destination, total, fichier.get("connexions", 1))
        if fichier.get("sha1"):
            somme = sha1_fichier(destination)
            if somme != fichier["sha1"]:
                destination.rename(destination.with_name(destination.name + ".corrompu"))
                raise SystemExit(f"{fichier['fichier']} : SHA-1 {somme} au lieu de {fichier['sha1']}")


def taille_http(url: str) -> int:
    """La taille annoncée par le serveur (en-tête Content-Length), 0 s'il ne la donne pas."""
    import requests

    try:
        with requests.get(url, headers=ENTETES, stream=True, timeout=60, allow_redirects=True) as r:
            if r.status_code != 200:
                return 0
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
    # un jeu de plusieurs fichiers HTTP (Wikidata) : seulement les fichiers téléchargés, pas ce qu'on en extrait dans le même dossier
    choisis = [dossier / f["fichier"] for f in jeu["fichiers_http"]] if "fichiers_http" in jeu else fichiers_de(dossier)
    sha1 = {f["fichier"]: f["sha1"] for f in jeu.get("fichiers_http", []) if f.get("sha1")}
    fichiers = [
        {"chemin": str(p.relative_to(dossier)), "octets": p.stat().st_size, "sha256": sha256_fichier(p)}
        | ({"sha1_publie_verifie": sha1[p.name]} if p.name in sha1 else {})
        for p in choisis
    ]
    manifeste = {
        "nom": nom,
        "source": jeu["source"],
        "origine": jeu.get("depot") or jeu.get("url") or [f["urls"] for f in jeu.get("fichiers_http", [])],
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
    elif jeu["source"] == "http-fichiers":
        verifier_place(dossier, sum(taille_http(f["urls"][0]) for f in jeu["fichiers_http"]), marge_go)
        telecharger_fichiers_http(jeu, dossier)
        version = jeu["version"]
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
