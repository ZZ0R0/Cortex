"""Les paquets tiers de la base de connaissance : lesquels, d'où vient leur source, sous quelle licence.

À quoi ça sert : M1 a trouvé que 192 valeurs neuves irréductibles du dev sont des noms de modules ou des noms importés tiers ou du dépôt,
et 52 des attributs de modules tiers (`models.CharField` de Django). Pour qu'ils deviennent pointables, la source de ces paquets doit être
dans une base. Ce module dit, pour chaque nom importé (`django`), la distribution PyPI qui le fournit (`Django`), et télécharge sa source
quand elle n'est pas dans le `.venv`.

Le téléchargement n'exécute rien : la page JSON de PyPI (`https://pypi.org/pypi/<distribution>/json`) donne la licence et les fichiers de
la dernière version ; on prend une roue (`.whl`, une archive zip) pure Python (`py3-none-any`), sinon une roue CPython 3.13 Linux x86-64,
sinon l'archive source (`.tar.gz`) — jamais `pip install` ni `setup.py`. On n'en extrait que les `.py` et `.pyi` du paquet demandé, avec un
contrôle des chemins (ni absolu, ni `..`). Les archives vont dans `data/corpus/paquets/_archives/`, les sources dans
`data/corpus/paquets/<nom importé>/` (chemins relatifs au dossier parent du paquet : `django/db/models/fields/__init__.py`).

Licences gardées (comme CommitPackFT, PLAN-AGENT §11.3) : MIT, BSD, Apache, PSF, ISC, ZPL, Unlicense, CC0, domaine public, HPND.
Écartées : GPL, LGPL, AGPL, MPL, EPL, et une licence illisible (notée « à vérifier »).

Exemple : `python -m connaissance.paquets --telecharger` → `data/connaissance/paquets.json` (nom importé → distribution, version,
licence, origine, fichiers, lignes, ou la raison de l'écart).
"""

from __future__ import annotations

import argparse
import io
import json
import re
import tarfile
import time
import urllib.request
import zipfile
from importlib import metadata
from pathlib import Path, PurePosixPath

from connaissance.sources import DONNEES, PAQUETS_TELECHARGES, SITE_PACKAGES

# Les noms importés retenus (les ~200 premiers de l'inventaire, hors modules du dépôt, hors Python 2, hors API d'un logiciel qui n'est pas
# sur PyPI — `sublime`, `rospy`, `lldb`, `RPi`, `gi`) → la distribution PyPI qui les fournit. Ordre : celui de l'inventaire.
DISTRIBUTIONS = {
    "django": "Django", "setuptools": "setuptools", "flask": "Flask", "pytest": "pytest", "numpy": "numpy", "requests": "requests",
    "rest_framework": "djangorestframework", "sqlalchemy": "SQLAlchemy", "nose": "nose", "mock": "mock", "six": "six",
    "matplotlib": "matplotlib", "click": "click", "pandas": "pandas", "yaml": "PyYAML", "twisted": "Twisted",
    "pkg_resources": "setuptools", "celery": "celery", "fabric": "fabric", "bs4": "beautifulsoup4", "werkzeug": "Werkzeug",
    "redis": "redis", "tornado": "tornado", "scipy": "scipy", "jinja2": "Jinja2", "unittest2": "unittest2", "wtforms": "WTForms",
    "discord": "discord.py", "alembic": "alembic", "zope": "zope.interface", "IPython": "ipython", "factory": "factory_boy",
    "torch": "torch", "PIL": "pillow", "astropy": "astropy", "dateutil": "python-dateutil", "lxml": "lxml", "invoke": "invoke",
    "pyramid": "pyramid", "boto3": "boto3", "pymongo": "pymongo", "pypandoc": "pypandoc", "cms": "django-cms",
    "haystack": "django-haystack", "scrapy": "Scrapy", "selenium": "selenium", "aiohttp": "aiohttp",
    "dj_database_url": "dj-database-url", "gevent": "gevent", "pip": "pip", "pytz": "pytz", "flask_login": "Flask-Login",
    "boto": "boto", "sklearn": "scikit-learn", "Cython": "Cython", "docopt": "docopt", "wagtail": "wagtail", "PySide": "PySide",
    "simplejson": "simplejson", "PyQt4": "PyQt4", "serial": "pyserial", "PyQt5": "PyQt5", "raven": "raven", "flask_wtf": "Flask-WTF",
    "pygame": "pygame", "bottle": "bottle", "tastypie": "django-tastypie", "django_filters": "django-filter", "psycopg2": "psycopg2",
    "markdown": "Markdown", "twilio": "twilio", "versioneer": "versioneer", "hypothesis": "hypothesis", "conans": "conan",
    "logbook": "Logbook", "future": "future", "oslo_config": "oslo.config", "keras": "keras", "south": "South", "mopidy": "Mopidy",
    "apscheduler": "APScheduler", "rq": "rq", "docutils": "docutils", "flask_sqlalchemy": "Flask-SQLAlchemy",
    "mongoengine": "mongoengine", "dotenv": "python-dotenv", "sympy": "sympy", "bson": "pymongo", "h5py": "h5py", "pbr": "pbr",
    "crispy_forms": "django-crispy-forms", "nltk": "nltk", "oslo_policy": "oslo.policy", "pyglet": "pyglet", "Crypto": "pycryptodome",
    "flask_script": "Flask-Script", "sphinx_rtd_theme": "sphinx-rtd-theme", "theano": "Theano", "flask_restful": "Flask-RESTful",
    "skimage": "scikit-image", "kivy": "Kivy", "networkx": "networkx", "testtools": "testtools", "peewee": "peewee", "attr": "attrs",
    "sphinx": "Sphinx", "debug_toolbar": "django-debug-toolbar", "tweepy": "tweepy", "elasticsearch": "elasticsearch",
    "kombu": "kombu", "reversion": "django-reversion", "git": "GitPython", "oauthlib": "oauthlib", "pygments": "Pygments",
    "flask_migrate": "Flask-Migrate", "jsonschema": "jsonschema", "cherrypy": "CherryPy", "webtest": "WebTest",
    "hamcrest": "PyHamcrest", "graphene": "graphene", "paver": "Paver", "marshmallow": "marshmallow", "cookiecutter": "cookiecutter",
    "paste": "Paste", "mako": "Mako", "sh": "sh", "taggit": "django-taggit", "bleach": "bleach", "eventlet": "eventlet",
    "babel": "Babel", "traitlets": "traitlets", "zmq": "pyzmq", "docker": "docker",
    # Cortex
    "pyarrow": "pyarrow", "tokenizers": "tokenizers", "tqdm": "tqdm", "spacy": "spacy", "datasets": "datasets",
    "huggingface_hub": "huggingface_hub", "transformers": "transformers", "_pytest": "pytest",
}
# fournis par une autre entrée (lus avec elle) : `pytest` n'a presque rien, son code est dans `_pytest`
COMPAGNONS = {"pytest": ["_pytest"]}
ECARTES_A_LA_MAIN = {"tensorflow": "plus d'un million de lignes, roue de 500 Mo : hors budget de cette première base"}
# Hors budget de la base des paquets tiers (mémoire du processus qui écrit ≤ 20 Go) : beaucoup de lignes pour peu de fichiers qui les
# importent. Leurs sources restent téléchargées ; une base de plus les prendra.
HORS_BUDGET = {"transformers": "1 166 534 lignes pour 1 fichier de Cortex et 0 de CommitPackFT",
               "twilio": "512 952 lignes (API REST générée) pour 32 fichiers", "sympy": "481 745 lignes pour 23 fichiers",
               "keras": "302 675 lignes pour 26 fichiers", "theano": "135 721 lignes pour 20 fichiers"}

# des licences que le texte court ne dit pas, lues dans le fichier LICENSE de la distribution
LICENCES_LUES = {"Dual License": "python-dateutil : Apache-2.0 ou BSD-3-Clause (fichier LICENSE)",
                 "pyglet": "BSD-3-Clause (fichier LICENSE du dépôt ; la page PyPI ne dit rien)",
                 "peewee": "MIT (fichier LICENSE du dépôt ; la page PyPI ne dit rien)",
                 "cookiecutter": "BSD-3-Clause (fichier LICENSE du dépôt ; la page PyPI ne dit rien)"}
PERMISES = re.compile(r"\b(MIT|BSD|Apache|PSF|Python Software Foundation|ISC|ZPL|Zope Public|Unlicense|CC0|Public Domain|HPND|"
                      r"Historical Permission|BSD-3-Clause|BSD-2-Clause|0BSD|Python-2\.0|MIT-CMU)\b", re.I)
INTERDITES = re.compile(r"\b(GPL|LGPL|AGPL|MPL|Mozilla Public|EPL|Eclipse Public|GNU)\b", re.I)
# un dossier qui n'est pas l'API d'un paquet : tests, exemples, code tiers embarqué
DOSSIERS_EXCLUS = re.compile(r"(^|/)(tests?|testing|_?vendor(ed)?|_vendored|externals?|benchmarks?|examples?|docs?)/")
# un sous-paquet privé de premier niveau (`torch/_inductor`) est écarté au-delà de ce nombre de lignes : c'est la machinerie interne
# d'un gros paquet (torch : `_inductor` 215 514 lignes, `_dynamo` 99 727, `_functorch` 32 376), pas son API ; `numpy/_core` (41 147
# lignes) et `torch/_C` (les talons officiels `.pyi` du module écrit en C) portent l'API publique et restent
PRIVE_MAX = 20_000
PRIVES_GARDES = ("_core", "_C")


def verdict_de_licence(texte: str) -> str | None:
    """« permise », « interdite » ou rien (illisible). Exemple : « BSD-3-Clause » → permise ; « LGPL-2.1 » → interdite ;
    « Dual License » → permise (lue à la main, `LICENCES_LUES`). « MIT OR GPL » est permise (on choisit la permise) ; « MPL-2.0 AND
    MIT » est interdite (les deux s'appliquent)."""
    if not texte:
        return None
    if texte in LICENCES_LUES:
        return "permise"
    permise, interdite = PERMISES.search(texte), INTERDITES.search(texte)
    if permise and interdite:
        return "permise" if re.search(r"\bOR\b|\bor\b|/", texte) else "interdite"   # « MPL-2.0 AND MIT » : les deux s'appliquent
    if permise:
        return "permise"
    if interdite:
        return "interdite"
    return None


def licence_pypi(info: dict) -> str:
    """Le texte de licence d'une page PyPI : l'expression SPDX ; sinon les classifieurs « License :: » s'il y en a (le champ `license`
    est souvent le texte entier, qui commence par « Copyright … ») ; sinon la première ligne du champ `license` ; sinon, pour une page
    muette, la licence lue à la main dans le dépôt (`LICENCES_LUES`, par nom de distribution)."""
    if info.get("license_expression"):
        return info["license_expression"]
    classifieurs = " ; ".join(c.split("::")[-1].strip() for c in info.get("classifiers") or [] if c.startswith("License ::"))
    if classifieurs:
        return classifieurs
    lic = (info.get("license") or "").strip().splitlines()
    if lic and len(lic[0]) < 120 and lic[0] != "UNKNOWN":
        return lic[0]
    return LICENCES_LUES.get(info.get("name", ""), "")


def licence_installee(distribution: str) -> str:
    """La licence d'une distribution installée dans le `.venv`, lue dans ses métadonnées."""
    try:
        m = metadata.metadata(distribution)
    except metadata.PackageNotFoundError:
        return ""
    if m.get("License-Expression"):
        return m["License-Expression"]
    lic = (m.get("License") or "").strip().splitlines()
    if lic and len(lic[0]) < 120:
        return lic[0]
    return " ; ".join(c.split("::")[-1].strip() for c in (m.get_all("Classifier") or []) if c.startswith("License ::"))


def choisir_fichier(urls: list[dict]) -> dict | None:
    """Le fichier à prendre dans une version PyPI : roue pure Python, sinon roue CPython 3.13 Linux x86-64 (la plus récente des
    étiquettes CPython si 3.13 manque), sinon l'archive source."""
    roues = [u for u in urls if u["filename"].endswith(".whl")]
    for u in roues:
        if re.search(r"-(py3|py2\.py3|py3\.py2)-none-any\.whl$", u["filename"]):
            return u
    linux = [u for u in roues if "manylinux" in u["filename"] and "x86_64" in u["filename"]]
    for etiquette in ("cp313-cp313", "cp312-cp312", "cp311-cp311", "abi3"):
        for u in linux:
            if etiquette in u["filename"]:
                return u
    sources = [u for u in urls if u["packagetype"] == "sdist"]
    return sources[0] if sources else None


def membres_du_paquet(noms: list[str], nom: str) -> dict[str, str]:
    """Dans la liste des chemins d'une archive, ceux du paquet `nom` : chemin dans l'archive → chemin relatif au dossier parent du
    paquet (`Django-5.2/django/db/__init__.py` → `django/db/__init__.py`). Le paquet est le dossier `nom/` le moins profond qui a un
    `__init__.py` (ou un paquet-espace : un dossier `nom/` qui contient des .py), sinon le module `nom.py` le moins profond."""
    candidats = []
    for chemin in noms:
        p = PurePosixPath(chemin)
        if p.is_absolute() or ".." in p.parts:
            continue
        parts = p.parts
        for i, part in enumerate(parts[:-1]):
            if part == nom:
                candidats.append((i, "/".join(parts[:i])))
                break
        if parts and parts[-1] == nom + ".py":
            candidats.append((len(parts) - 1, "/".join(parts[:-1]) + ("#module" if True else "")))
    if not candidats:
        return {}
    profondeur, prefixe = min(candidats)
    sortie = {}
    if prefixe.endswith("#module"):
        dossier = prefixe[:-len("#module")]
        cible = (dossier + "/" if dossier else "") + nom + ".py"
        return {cible: nom + ".py"} if cible in noms else {}
    debut = (prefixe + "/" if prefixe else "") + nom + "/"
    for chemin in noms:
        if chemin.startswith(debut) and (chemin.endswith(".py") or chemin.endswith(".pyi")):
            p = PurePosixPath(chemin)
            if ".." in p.parts or p.is_absolute():
                continue
            sortie[chemin] = chemin[len(prefixe) + 1 if prefixe else 0:]
    return sortie


def lire_archive(octets: bytes, nom_fichier: str) -> dict[str, bytes]:
    """Tous les fichiers .py / .pyi d'une archive (zip ou tar) : chemin → octets. Rien n'est écrit ni exécuté."""
    sortie = {}
    if nom_fichier.endswith((".whl", ".zip")):
        with zipfile.ZipFile(io.BytesIO(octets)) as z:
            for info in z.infolist():
                if not info.is_dir() and info.filename.endswith((".py", ".pyi")) and info.file_size < 5_000_000:
                    sortie[info.filename] = z.read(info)
    else:
        with tarfile.open(fileobj=io.BytesIO(octets)) as t:
            for m in t.getmembers():
                if m.isfile() and m.name.endswith((".py", ".pyi")) and m.size < 5_000_000:
                    f = t.extractfile(m)
                    if f is not None:
                        sortie[m.name] = f.read()
    return sortie


def telecharger(nom: str, distribution: str, journal=print) -> dict:
    """Télécharge la source du paquet `nom` (distribution PyPI `distribution`) dans `PAQUETS_TELECHARGES/<nom>/` si sa licence est
    permise ; rend la fiche (version, licence, fichier, nombre de fichiers) ou la raison de l'écart."""
    with urllib.request.urlopen(f"https://pypi.org/pypi/{distribution}/json", timeout=60) as r:
        page = json.load(r)
    info = page["info"]
    licence = licence_pypi(info)
    verdict = verdict_de_licence(licence)
    fiche = {"distribution": distribution, "version": info.get("version"), "licence": licence, "verdict de licence": verdict or "à vérifier"}
    if verdict != "permise":
        fiche["écarté"] = f"licence {verdict or 'illisible'} : {licence!r}"
        return fiche
    fichier = choisir_fichier(page.get("urls") or [])
    if fichier is None:
        fiche["écarté"] = "aucun fichier téléchargeable"
        return fiche
    archives = PAQUETS_TELECHARGES / "_archives"
    archives.mkdir(parents=True, exist_ok=True)
    chemin_archive = archives / fichier["filename"]
    if not chemin_archive.exists():
        with urllib.request.urlopen(fichier["url"], timeout=600) as r:
            chemin_archive.write_bytes(r.read())
    fiche["fichier"] = fichier["filename"]
    contenus = lire_archive(chemin_archive.read_bytes(), fichier["filename"])
    for n in [nom] + COMPAGNONS.get(nom, []):
        membres = membres_du_paquet(sorted(contenus), n)
        dossier = PAQUETS_TELECHARGES / nom
        for source, relatif in membres.items():
            destination = dossier / relatif
            if not destination.resolve().is_relative_to(dossier.resolve()):
                continue
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(contenus[source])
        fiche.setdefault("fichiers extraits", 0)
        fiche["fichiers extraits"] += len(membres)
    if not fiche.get("fichiers extraits"):
        fiche["écarté"] = f"le paquet {nom} n'est pas dans {fichier['filename']}"
    return fiche


def source_installee(nom: str) -> Path | None:
    """Le dossier (ou le fichier) du paquet dans `site-packages` du `.venv`, s'il y est en source."""
    if (SITE_PACKAGES / nom).is_dir() and any((SITE_PACKAGES / nom).rglob("*.py")):
        return SITE_PACKAGES / nom
    if (SITE_PACKAGES / f"{nom}.py").is_file():
        return SITE_PACKAGES / f"{nom}.py"
    return None


def fichiers_du_paquet(nom: str) -> tuple[dict[str, Path], str]:
    """Les fichiers d'un paquet (chemin relatif au dossier parent du paquet → fichier), hors `DOSSIERS_EXCLUS`, et leur origine
    (« site-packages », « téléchargé » ou rien). Exemple : `fichiers_du_paquet("requests")` → ({"requests/api.py": …}, "site-packages")."""
    sortie: dict[str, Path] = {}
    for n in [nom] + COMPAGNONS.get(nom, []):
        installe = source_installee(n)
        if installe is not None:
            origine, racine = "site-packages", SITE_PACKAGES
            fichiers = [installe] if installe.is_file() else sorted(installe.rglob("*.py*"))
        else:
            dossier = PAQUETS_TELECHARGES / nom
            if not dossier.is_dir():
                continue
            origine, racine = "téléchargé", dossier
            fichiers = sorted(p for p in (dossier / n).rglob("*.py*")) if (dossier / n).is_dir() else \
                ([dossier / f"{n}.py"] if (dossier / f"{n}.py").is_file() else [])
        lignes_prive: dict[str, int] = {}
        for p in fichiers:
            parts = p.relative_to(racine).parts
            if len(parts) > 2 and parts[1].startswith("_") and p.suffix in (".py", ".pyi") and p.is_file():
                lignes_prive[parts[1]] = lignes_prive.get(parts[1], 0) + p.read_bytes().count(b"\n")
        ecartes = {d for d, n in lignes_prive.items() if n > PRIVE_MAX and d not in PRIVES_GARDES}
        for p in fichiers:
            if p.suffix not in (".py", ".pyi") or "__pycache__" in p.parts or not p.is_file():
                continue
            relatif = p.relative_to(racine).as_posix()
            interieur = relatif.split("/", 1)[1] if "/" in relatif else ""
            if DOSSIERS_EXCLUS.search("/" + interieur.rsplit("/", 1)[0] + "/") if "/" in interieur else False:
                continue
            if "/" in interieur and interieur.split("/", 1)[0] in ecartes:
                continue
            if p.suffix == ".pyi" and p.with_suffix(".py").is_file():
                continue                                   # le .py fait foi ; le .pyi seul décrit un module écrit en C
            sortie[relatif] = p
    return sortie, (origine if sortie else "")


def main() -> None:
    parser = argparse.ArgumentParser(description="les paquets tiers de la base de connaissance : licence, source, téléchargement")
    parser.add_argument("--telecharger", action="store_true")
    parser.add_argument("--premiers", type=int, default=None, help="seulement les n premiers noms")
    arguments = parser.parse_args()
    PAQUETS_TELECHARGES.mkdir(parents=True, exist_ok=True)
    fiches = {}
    for i, (nom, distribution) in enumerate(DISTRIBUTIONS.items()):
        if arguments.premiers is not None and i >= arguments.premiers:
            break
        if nom in COMPAGNONS.values() or any(nom in v for v in COMPAGNONS.values()):
            continue
        if source_installee(nom) is not None:
            licence = licence_installee(distribution)
            fiche = {"distribution": distribution, "origine": "site-packages", "licence": licence,
                     "verdict de licence": verdict_de_licence(licence) or "à vérifier"}
            try:
                fiche["version"] = metadata.version(distribution)
            except metadata.PackageNotFoundError:
                pass
            if fiche["verdict de licence"] == "interdite":
                fiche["écarté"] = f"licence interdite : {licence!r}"
        elif nom in ECARTES_A_LA_MAIN:
            fiche = {"distribution": distribution, "écarté": ECARTES_A_LA_MAIN[nom]}
        elif arguments.telecharger:
            try:
                fiche = telecharger(nom, distribution)
                fiche["origine"] = "téléchargé"
            except Exception as erreur:  # noqa: BLE001 — une page absente, un réseau coupé : noté, on continue
                fiche = {"distribution": distribution, "écarté": f"{type(erreur).__name__}: {erreur}"}
            time.sleep(0.2)
        else:
            fiche = {"distribution": distribution, "écarté": "non téléchargé"}
        if "écarté" not in fiche:
            fichiers, origine = fichiers_du_paquet(nom)
            fiche["fichiers"] = len(fichiers)
            fiche["lignes"] = sum(p.read_bytes().count(b"\n") for p in fichiers.values())
            if not fichiers:
                fiche["écarté"] = "aucun .py"
        fiches[nom] = fiche
        print(nom, json.dumps(fiche, ensure_ascii=False), flush=True)
    DONNEES.mkdir(parents=True, exist_ok=True)
    (DONNEES / "paquets.json").write_text(json.dumps(fiches, ensure_ascii=False, indent=1), encoding="utf-8")
    gardes = {k: v for k, v in fiches.items() if "écarté" not in v}
    print(f"gardés {len(gardes)} / {len(fiches)}, lignes {sum(v['lignes'] for v in gardes.values())}")


if __name__ == "__main__":
    main()
