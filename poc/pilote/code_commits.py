"""Les vrais commits comme tâches du pilote (PLAN-REFLEXION §17) : le jeu, le juge du protocole, le solveur guidé par le message.

À quoi ça sert : le pilote sur le code (`code_boucle.py`) réussit les tâches fabriquées (325 / 367) et 0 / 31 commits, parce que le but
d'un commit (« appliquer à X le commit « message » ») ne dit pas le texte d'après. Ici la demande EST le message du commit, et la tâche
est jugée par le protocole commun au témoin sans takalaya (rapport `docs/rapports-agents/2026-11-01-temoin-sans-takalaya.md` §0) :

- **entrée** : la première ligne du message du commit (200 caractères au plus) + le fichier d'AVANT (la base takalaya de ce fichier,
  construite par `code_python.differences.rejouer` comme pour les tâches de commit de la réflexion) ; jamais le texte d'après ;
- **sortie** : le fichier tel que la version du code le rend après les actions du pilote ;
- **succès** : (1) pytest du commit vert (Cortex, 84 commits avec tests : copie de `poc/` à l'état d'AVANT, fichiers produits posés,
  fichiers de test du commit à l'état d'APRÈS, la commande pytest du commit) ; (2) tous les fichiers `M` du commit ont le même arbre
  `ast` que le texte d'après ; (3) le même critère par fichier ; (4) le fichier produit diffère de l'avant et compile.

Deux sources : les **100 commits de Cortex** (`data/jeux/code/modifications_git.jsonl`, 331 fichiers `M`), partagés 50 dev / 50 test
par `temoin/partage.py` (graine 20261101, `data/jeux/code/partage-commits-20261101.json`) — jamais vus à l'entraînement ; et
**CommitPackFT** (`operations_commitpackft.jsonl`, 35 094 fichiers analysables), partagé par dépôt (`data/jeux/temoin/partage-commitpackft-
20261101.json` : 5 % test, 2 % dev, le reste train).

**Le contrôle neutre** : le contrôle du but `appliquer_commit` de la réflexion compare le rendu au texte d'après et dit l'octet du premier
écart — une fuite de la cible. Ici (`installer_controle_neutre`) le contrôle d'une tâche de commit ne fait que compiler ; `lancer_tests`
ne lance pas pytest dans la boucle (le témoin ne le peut pas non plus) : le juge vient après, hors de la tâche.

**Le solveur guidé par le message** (`solveur_commit_demande`) : le solveur de la réflexion navigue vers la portée à modifier par les
parties du fichier (`lire #f corps#9`) parce qu'il connaît la cible. Celui-ci, quand le nom de la portée est un mot du message et que
`resolve_name` le trouve depuis le fichier, y va par `chercher <mot> in #fichier` — la démonstration que le pilote doit imiter : lire la
demande, résoudre un de ses mots dans la base, ouvrir la sous-tâche là.

Exemple : `cd poc && ../.venv/bin/python -m pilote.code_commits --source commitpackft --splits dev --solveur --limite 200` mesure la
borne haute (le solveur qui connaît la cible) sur 200 fichiers du dev de CommitPackFT.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import multiprocessing
import os
import pickle
import re
import shutil
import subprocess
import tarfile
import tempfile
import time
import zlib
from collections import Counter
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parent.parent
DEPOT = RACINE_POC.parent
JEUX_CODE = RACINE_POC / "data" / "jeux" / "code"
DOSSIER = RACINE_POC / "data" / "jeux" / "pilote" / "commits"
MESURES = RACINE_POC / "data" / "mesures"
GRAINE = 20261101
PARTAGE_COMMITS = JEUX_CODE / f"partage-commits-{GRAINE}.json"
PARTAGE_COMMITPACKFT = RACINE_POC / "data" / "jeux" / "temoin" / f"partage-commitpackft-{GRAINE}.json"
DONNEES_COMMITPACKFT = JEUX_CODE / "commitpackft" / "data.jsonl"
DELAI_PYTEST = 600
_ETAT: dict = {}


# ═══════════════════════════════ le module takalaya ═══════════════════════════════

def module_takalaya():
    """Le module takalaya de l'environnement vivant de la réflexion (`reflexion/module.py`, commit b25387d, ou celui que
    `CORTEX_TAKALAYA_REFLEXION` désigne) ; à défaut celui du `.venv`."""
    from pilote.code_gel import module_de_la_reflexion
    tk = module_de_la_reflexion()
    if tk is None:
        import takalaya as tk  # noqa: N813 — le même nom que le module chargé par son chemin
    return tk


# ═══════════════════════════════ les paquets ═══════════════════════════════

def cibles_pytest(commit: dict) -> list[str]:
    """Les cibles pytest d'un commit de Cortex (« tests/test_dates.py::test_x »), lues dans la commande de ses tests ; rien s'il n'en a pas.

    Exemple : `cd poc && ../.venv/bin/python -m pytest -q tests/test_ingestion.py::test_a tests/test_ingestion.py::test_b` →
    ["tests/test_ingestion.py::test_a", "tests/test_ingestion.py::test_b"].
    """
    return [x for test in commit.get("tests") or [] for x in test["commande"].split("pytest -q ", 1)[1].split()]


def commits_de_cortex() -> dict[str, dict]:
    """Les 100 commits du jeu git, par sha."""
    return {c["sha"]: c for c in (json.loads(l) for l in (JEUX_CODE / "modifications_git.jsonl").open(encoding="utf-8"))}


def partage_de_cortex() -> dict[str, str]:
    """sha → « dev » ou « test » (le partage du témoin, graine 20261101)."""
    p = json.loads(PARTAGE_COMMITS.read_text(encoding="utf-8"))
    return {c["sha"]: split for split in ("dev", "test") for c in p[split]}


def paquets_de_cortex(splits: set[str]) -> list[dict]:
    """Un paquet par fichier `M` des commits de Cortex des côtés demandés : sha, message (première ligne), chemin, avant, après, cibles
    pytest, côté. L'ordre : celui de `paquets_git` (le fichier des commits, puis `git diff`), stable."""
    from code_python.jeu_operations import paquets_git
    commits = commits_de_cortex()
    partage = partage_de_cortex()
    sortie = []
    for p in paquets_git(JEUX_CODE / "modifications_git.jsonl"):
        split = partage.get(p["sha"])
        if split not in splits:
            continue
        sortie.append({**p, "cibles_pytest": cibles_pytest(commits[p["sha"]]), "split": split, "depot": "Cortex"})
    return sortie


def textes_de_commitpackft(numeros: set[int]) -> dict[int, tuple[str, str]]:
    """numero (ligne de `commitpackft/data.jsonl`) → (texte d'avant, texte d'après), pour les numéros demandés (une lecture du fichier)."""
    sortie = {}
    with DONNEES_COMMITPACKFT.open(encoding="utf-8") as f:
        for k, ligne in enumerate(f):
            if k in numeros:
                d = json.loads(ligne)
                sortie[k] = (d["old_contents"], d["new_contents"])
    return sortie


def paquets_de_commitpackft(splits: set[str], ops_max: int | None = None, ops_min: int = 1, limite: int | None = None) -> list[dict]:
    """Un paquet par fichier de CommitPackFT des côtés demandés (le partage du témoin, par dépôt), analysable, dont le rejeu tient en
    `ops_max` opérations (toutes par défaut) ; `limite` : un échantillon régulier (un fichier sur n), le même à chaque appel."""
    partage = json.loads(PARTAGE_COMMITPACKFT.read_text(encoding="utf-8"))
    voulus = {n: split for split in ("train", "dev", "test") if split in splits for n in partage[split]}
    choisis = []
    for ligne in (JEUX_CODE / "operations_commitpackft.jsonl").open(encoding="utf-8"):
        o = json.loads(ligne)
        n_ops = len(o.get("operations") or [])
        if o["numero"] not in voulus or o["niveau"] == "non analysable" or not o["operations"]:
            continue
        if n_ops < ops_min or (ops_max is not None and n_ops > ops_max):
            continue
        choisis.append(o)
    if limite and len(choisis) > limite:
        choisis = choisis[:: max(1, len(choisis) // limite)][:limite]
    textes = textes_de_commitpackft({o["numero"] for o in choisis})
    sortie = []
    for o in choisis:
        avant, apres = textes[o["numero"]]
        sortie.append({"source": "commitpackft", "sha": o["commit"], "numero": o["numero"], "depot": o["depot"], "message": o["message"],
                       "chemin": o["chemin"], "avant": avant, "apres": apres, "cibles_pytest": [], "split": voulus[o["numero"]],
                       "operations": len(o["operations"]), "niveau": o["niveau"]})
    return sortie


def taches(source: str, splits: set[str], ops_max: int | None = None, limite: int | None = None) -> list[dict]:
    """Les tâches d'une source : `{"id": "commit:<sha7>:<chemin>", "famille": "commit", "split", "paquet"}` (la forme de
    `code_demonstrations.taches_de_commits`)."""
    paquets = paquets_de_cortex(splits) if source == "cortex" else paquets_de_commitpackft(splits, ops_max, limite=limite)
    sortie = []
    for p in paquets:
        if source == "cortex" and limite and len(sortie) >= limite:
            break
        sortie.append({"id": f"commit:{p['sha'][:7]}:{p['chemin']}", "famille": "commit", "split": p["split"], "paquet": p,
                       "erreur": None, "N": 0, "fichier": p["chemin"], "source": source})
    return sortie


# ═══════════════════════════════ le monde d'une tâche et le contrôle neutre ═══════════════════════════════

def monde_de_la_tache(tk, tache: dict):
    """(monde, tâche préparée) : la base du fichier d'avant et les opérations de référence (`reflexion.taches.tache_de_commit`), sans
    lanceur de tests (pytest vient après, par le juge). Lève ValueError si le rejeu n'atteint pas le texte d'après."""
    from reflexion.taches import tache_de_commit
    r = tache_de_commit(tk, tache["paquet"])
    if r is None:
        raise ValueError("rejeu sans texte d'après")
    monde, preparee = r
    preparee["split"] = tache["split"]
    preparee["source"] = tache.get("source")
    return monde, preparee


def installer_controle_neutre() -> None:
    """Remplace, dans ce processus, le contrôle du but `appliquer_commit` de `reflexion.controles` par une compilation seule : le pilote ne
    reçoit jamais « le rendu diffère du texte d'après à l'octet k ». Les autres buts gardent leur contrôle. Idempotent."""
    from reflexion import controles
    if getattr(controles, "_controle_neutre", False):
        return
    origine = controles.controle

    def controle(env, cadre):
        if cadre.sorte == "appliquer_commit":
            ok, detail, _ = controles.compiler(env)
            return ok, ("compilation seule (pas de texte d'après) : " + detail)
        return origine(env, cadre)
    controles.controle = controle
    controles._controle_neutre = True


# ═══════════════════════════════ le juge ═══════════════════════════════

def arbre(texte: str) -> str | None:
    """`ast.dump` d'un texte Python, ou rien s'il ne s'analyse pas."""
    import warnings
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            return ast.dump(ast.parse(texte))
    except (SyntaxError, ValueError, RecursionError):
        return None


def juger_fichier(rendu: str, avant: str, apres: str) -> dict:
    """Les critères par fichier : compile, diffère de l'avant, arbre identique à l'après (critère 3), mesure faible (critère 4)."""
    a = arbre(rendu)
    compile_ = a is not None
    differe = rendu != avant
    apres_a = arbre(apres)
    identique = compile_ and a == apres_a
    return {"compile": compile_, "diffère": differe, "ast identique": identique, "faible": compile_ and differe,
            "trivial": arbre(avant) == apres_a,          # l'arbre d'avant est déjà celui d'après : un commit de commentaires
            "octets rendus": len(rendu.encode("utf-8")), "octets après": len(apres.encode("utf-8"))}


def unites_changees(avant: str, apres: str) -> set[str]:
    """Les unités (fonction ou classe la plus intérieure, ou « module ») dont les lignes d'avant changent entre deux textes — la mesure
    « bonne fonction » du protocole du témoin (§0.2) : les lignes d'avant que le produit change tombent-elles dans une unité que la
    référence change ?"""
    import difflib
    try:
        racine = ast.parse(avant)
    except SyntaxError:
        return set()
    unites: list[tuple[int, int, str]] = []
    for n in ast.walk(racine):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            unites.append((n.lineno, n.end_lineno or n.lineno, n.name))
    lignes_avant = avant.splitlines()
    touchees = set()
    for op, i1, i2, _, _ in difflib.SequenceMatcher(None, lignes_avant, apres.splitlines(), autojunk=False).get_opcodes():
        if op == "equal":
            continue
        for ligne in range(i1 + 1, max(i2, i1 + 1) + 1):
            dedans = [u for u in unites if u[0] <= ligne <= u[1]]
            touchees.add(min(dedans, key=lambda u: u[1] - u[0])[2] if dedans else "module")
    return touchees


def copie_du_commit(sha: str, parent: str) -> Path:
    """Une copie de `poc/` à l'état d'AVANT du commit (`git archive <parent> poc`, sans `data/`), avec un lien `.venv` ; faite une fois,
    dans `data/jeux/pilote/commits/copies/<parent court>/`."""
    cible = DOSSIER / "copies" / parent[:12]
    if not (cible / "poc").exists():
        provisoire = cible.with_name(cible.name + ".provisoire")
        shutil.rmtree(provisoire, ignore_errors=True)
        provisoire.mkdir(parents=True)
        archive = subprocess.run(["git", "archive", parent, "poc"], cwd=DEPOT, capture_output=True, check=True).stdout
        import io
        with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
            tar.extractall(provisoire, filter="data")
        shutil.rmtree(provisoire / "poc" / "data", ignore_errors=True)
        if not (provisoire / ".venv").exists():
            os.symlink(DEPOT / ".venv", provisoire / ".venv")
        provisoire.rename(cible)
    return cible


def pytest_du_commit(commit: dict, textes_produits: dict[str, str], delai: int = DELAI_PYTEST) -> dict:
    """Le critère (1) du protocole : dans une copie de `poc/` à l'état d'avant, poser les fichiers produits (chemin « poc/… » → texte), puis
    les fichiers de test que nomme la commande du commit à l'état d'APRÈS, et lancer la commande (`-p no:cacheprovider`, délai 600 s).
    Rend {ok, détail, secondes}. Les écritures sont faites dans une copie éphémère de la copie (plusieurs juges en parallèle)."""
    cibles = cibles_pytest(commit)
    if not cibles:
        return {"ok": None, "détail": "pas de tests", "secondes": 0.0}
    base = copie_du_commit(commit["sha"], commit["parent"])
    debut = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="juge-", dir=DOSSIER / "copies") as tmp:
        racine = Path(tmp)
        shutil.copytree(base / "poc", racine / "poc", symlinks=True)
        os.symlink(DEPOT / ".venv", racine / ".venv")
        for chemin, texte in textes_produits.items():
            (racine / chemin).parent.mkdir(parents=True, exist_ok=True)
            (racine / chemin).write_text(texte, encoding="utf-8")
        for fichier in sorted({c.split("::")[0] for c in cibles}):
            try:
                texte = subprocess.run(["git", "show", f"{commit['sha']}:poc/{fichier}"], cwd=DEPOT, capture_output=True, text=True,
                                       check=True).stdout
            except subprocess.CalledProcessError:
                continue
            (racine / "poc" / fichier).parent.mkdir(parents=True, exist_ok=True)
            (racine / "poc" / fichier).write_text(texte, encoding="utf-8")
        env = {k: v for k, v in os.environ.items() if not k.startswith("PYTEST")}
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        try:
            r = subprocess.run([str(DEPOT / ".venv" / "bin" / "python"), "-m", "pytest", "-q", "-p", "no:cacheprovider", *cibles],
                               cwd=racine / "poc", capture_output=True, text=True, timeout=delai, env=env)
            ok, detail = r.returncode == 0, (r.stdout.strip().splitlines() or [""])[-1][:200]
        except subprocess.TimeoutExpired:
            ok, detail = False, f"délai de {delai} s dépassé"
    return {"ok": ok, "détail": detail, "secondes": round(time.perf_counter() - debut, 1)}


def juger_commit(commit: dict, produits: dict[str, dict], avec_pytest: bool = True) -> dict:
    """Le bilan d'un commit de Cortex : `produits` = chemin → {rendu, avant, après} pour ses fichiers `M` ; critères (2) et (1)."""
    fichiers = {c: juger_fichier(p["rendu"], p["avant"], p["après"]) for c, p in produits.items()}
    for c, p in produits.items():
        ref = unites_changees(p["avant"], p["après"])
        obtenu = unites_changees(p["avant"], p["rendu"])
        fichiers[c]["unités de la référence"] = sorted(ref)
        fichiers[c]["unités changées"] = sorted(obtenu)
        fichiers[c]["bonne fonction"] = bool(obtenu) and bool(obtenu & ref)
        fichiers[c]["unités justes / changées"] = [len(obtenu & ref), len(obtenu)]
    tous_identiques = bool(fichiers) and all(f["ast identique"] for f in fichiers.values())
    bilan = {"sha": commit["sha"], "fichiers": fichiers, "ast identique (commit)": tous_identiques,
             "bon fichier": bool(fichiers) and all(f["diffère"] for f in fichiers.values())}
    if avec_pytest and commit.get("tests"):
        bilan["pytest"] = pytest_du_commit(commit, {c: p["rendu"] for c, p in produits.items()})
    return bilan


# ═══════════════════════════════ où agir : les portées de la référence ═══════════════════════════════

def portees_de_reference(monde, tache: dict) -> dict:
    """Les portées (fonction ou classe de premier niveau, ou le fichier) que les opérations de référence touchent : ids et noms."""
    ids = []
    for portee, _ in tache["morceaux"]:
        if isinstance(portee, int) and portee not in ids and portee != monde.attache:
            ids.append(portee)
    noms = [monde.m.name(p) for p in ids]
    return {"ids": ids, "noms": [n for n in noms if n], "fichier": monde.attache,
            "au niveau du fichier": any(p == monde.attache or isinstance(p, str) for p, _ in tache["morceaux"])}


def endroits_d_une_trajectoire(pas: list[dict], env) -> dict:
    """Où le pilote a agi : les cibles de ses `ouvrir_sous_tâche modifier_portée`, et les calques `dans=` de ses opérations, ramenés à la
    portée de premier niveau sous le fichier (ou le fichier)."""
    from reflexion.taches import CLES_DE_PORTEE
    cibles, calques = [], []
    for p in pas:
        a = p["action"]
        if a.startswith("ouvrir_sous_tâche modifier_portée #"):
            cibles.append(int(a.split()[2][1:]))
        elif a.startswith("<op>") and p["retour"].startswith("ok"):
            m = re.search(r"\bdans=#(\d+)", a)
            if m:
                calques.append(int(m.group(1)))
            elif a.split()[1] in CLES_DE_PORTEE and a.split()[1] in ("lier", "délier", "remplacer", "renommer"):
                m = re.search(r"#(\d+)", a)
                if m:
                    calques.append(int(m.group(1)))
    fichier = env.monde.attache

    def portee(n: int) -> int:
        chemin = env.m.calque_path(n) if n < 2 ** 31 else []
        if fichier in chemin:
            k = chemin.index(fichier)
            if k >= 1:
                return chemin[k - 1]
        return fichier
    return {"sous-tâches": sorted(set(cibles)), "portées visées": sorted({portee(n) for n in cibles + calques})}


# ═══════════════════════════════ le solveur guidé par le message ═══════════════════════════════

MOT_DU_MESSAGE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def mots_du_message(message: str) -> list[str]:
    """Les mots d'un message qui ont la forme d'un identifiant Python (les morceaux d'un chemin ou d'un nom pointé comptent chacun),
    dans l'ordre, sans doublon. Exemple : « Add fuel-download to installed scripts » → ["Add", "fuel", "download", "to", …]."""
    return list(dict.fromkeys(MOT_DU_MESSAGE.findall(message)))


def solveur_commit_demande(rec, tache: dict) -> None:
    """Le solveur de commit de la réflexion (`solveurs.solveur_commit`), à une différence : quand le nom d'une portée à modifier est un
    mot du message et que `resolve_name` le trouve depuis le fichier, la portée est atteinte par `chercher <mot> in #fichier` (le nœud
    trouvé entre dans les VUS : il devient pointable) au lieu de la navigation par les parties (`lire #fichier corps#9`)."""
    from code_python.convention import ecrire_op, valeur_en_texte
    from reflexion.solveurs import aller_a, garder_et_rendre, morceaux_bornes, presents, rendre_visibles, texte_de_copie
    env = rec.env
    fichier = tache["but"]["cible"]
    mots = set(mots_du_message(tache["but"].get("message", "")))
    rec.faire(f"lire #{fichier}")
    remplaces = {o["nouveau"]: o["ancien"] for _, ops in tache["morceaux"] for o in ops
                 if o["op"] == "remplacer" and isinstance(o["nouveau"], str) and isinstance(o["ancien"], int)}
    for portee, ops in morceaux_bornes(tache["morceaux"], 8):
        cible = portee if isinstance(portee, int) else fichier
        # un calque que le commit crée au niveau du fichier : « neuf » (un mot, pointable ; le solveur de la réflexion écrit « calque
        # neuf 3 », une valeur à blancs qu'une action du pilote ne peut pas porter)
        partie = env.m.name(cible) if isinstance(portee, int) else "neuf"
        if cible != fichier and f"#{cible}" not in presents(env):
            nom = env.m.name(cible)
            if nom in mots and env.m.resolve_name(nom, fichier) == cible:
                rec.faire(f"chercher {nom} in #{fichier}")
            else:
                aller_a(rec, cible)
        rec.faire(f"ouvrir_sous_tâche modifier_portée #{cible} partie={valeur_en_texte(partie or '?')}")
        ok = True
        for o in ops:
            texte = None
            if o["op"] == "créer" and o["id"] in remplaces:
                texte = texte_de_copie(env, o, remplaces[o["id"]])
            texte = texte or ecrire_op(o)
            rendre_visibles(rec, texte)
            if not rec.faire(texte).startswith("ok"):
                ok = False
                break
        garder_et_rendre(rec, ok)
    ok = rec.faire("lancer_tests").startswith("ok")
    rec.faire("rendre fait" if ok else "rendre échec")


# ═══════════════════════════════ les références : le solveur, ne rien changer ═══════════════════════════════

def jouer_solveur(tache: dict) -> bytes:
    """Une tâche jouée par le solveur guidé par le message (la borne haute de l'environnement : il connaît les opérations) ; rend son bilan
    par fichier, le rendu, et où il a agi."""
    import warnings
    from reflexion import solveurs
    from reflexion.environnement import Environnement
    warnings.simplefilter("ignore", SyntaxWarning)           # les `\%` des sources de CommitPackFT, à chaque `compile()`
    tk = _ETAT["tk"]
    installer_controle_neutre()
    p = tache["paquet"]
    debut = time.perf_counter()
    try:
        monde, preparee = monde_de_la_tache(tk, tache)
    except Exception as e:  # noqa: BLE001 — un rejeu qui n'atteint pas le texte d'après : compté
        return zlib.compress(pickle.dumps({"id": tache["id"], "split": tache["split"], "exclue": f"{type(e).__name__}: {str(e)[:200]}"}))
    env = Environnement(monde, preparee)
    rec = solveurs.Enregistreur(env, avec_fenetres=False)
    exception = None
    try:
        solveur_commit_demande(rec, preparee)
    except Exception as e:  # noqa: BLE001
        exception = f"{type(e).__name__}: {str(e)[:200]}"
    rendu = env.m.render_source(monde.attache, env.v_code)
    reference = portees_de_reference(monde, preparee)
    endroits = endroits_d_une_trajectoire(rec.pas, env)
    env.fermer()
    bilan = {"id": tache["id"], "split": tache["split"], "sha": p["sha"], "chemin": p["chemin"], "message": p["message"],
             "niveau": preparee["niveau"], "opérations": preparee["operations"], "pas": len(rec.pas), "exception": exception,
             "verdict rendu": env.verdict, "rendu": rendu, **juger_fichier(rendu, p["avant"], p["apres"]),
             "portées de la référence": reference["noms"], "au niveau du fichier": reference["au niveau du fichier"],
             "portées nommées dans le message": [n for n in reference["noms"] if n in set(mots_du_message(p["message"]))],
             "atteintes par chercher": sum(1 for x in rec.pas if x["action"].startswith("chercher ")),
             "hors du masque": sum(1 for x in rec.pas if not x.get("dans_le_masque", True)),
             "bon endroit": bool(set(endroits["portées visées"]) & set(reference["ids"] + [reference["fichier"]])),
             "secondes": round(time.perf_counter() - debut, 2), "trajectoire": [(x["action"], x["retour"][:120]) for x in rec.pas]}
    return zlib.compress(pickle.dumps(bilan))


def resumer_fichiers(bilans: list[dict]) -> dict:
    """Les critères par fichier agrégés, par côté."""
    sortie = {}
    for split in sorted({b["split"] for b in bilans}):
        bs = [b for b in bilans if b["split"] == split]
        n = len(bs)
        sortie[split] = {"fichiers": n, "ast identique": sum(b["ast identique"] for b in bs),
                         # un commit « réel non trivial » : l'arbre d'avant diffère de celui d'après (pas un commit de commentaires ou de
                         # mise en forme, que « ne rien changer » réussit aussi ; rapport des commits §3, point 1)
                         "ast identique non trivial": sum(b["ast identique"] and not b.get("trivial", False) for b in bs),
                         "fichiers triviaux (arbre d'avant = arbre d'après)": sum(bool(b.get("trivial", False)) for b in bs),
                         "compile": sum(b["compile"] for b in bs),
                         "diffère de l'avant": sum(b["diffère"] for b in bs), "faible (diffère et compile)": sum(b["faible"] for b in bs),
                         "bon endroit": sum(bool(b.get("bon endroit")) for b in bs),
                         "portées nommées dans le message / portées": [sum(len(b.get("portées nommées dans le message", [])) for b in bs),
                                                                        sum(len(b.get("portées de la référence", [])) for b in bs)],
                         "fichiers dont une portée est nommée dans le message": sum(bool(b.get("portées nommées dans le message")) for b in bs),
                         "exceptions": sum(bool(b.get("exception")) for b in bs), "hors du masque": sum(b.get("hors du masque", 0) for b in bs),
                         "pas (médiane)": sorted(b["pas"] for b in bs)[n // 2] if n else 0,
                         "par niveau": dict(Counter(b["niveau"] for b in bs))}
    return sortie


def resumer_commits(bilans: list[dict], source: str, avec_pytest: bool) -> dict:
    """Pour Cortex : les critères par commit (2) et (1), depuis les bilans par fichier (tous les fichiers `M` du commit doivent être là)."""
    if source != "cortex":
        return {}
    commits = commits_de_cortex()
    partage = partage_de_cortex()
    par_commit: dict[str, dict] = {}
    for b in bilans:
        c = commits[b["sha"]]
        attendus = sorted(f["chemin"] for f in c["fichiers_py"] if f["statut"] == "M")
        par_commit.setdefault(b["sha"], {"attendus": attendus, "produits": {}})
        par_commit[b["sha"]]["produits"][b["chemin"]] = b
    sortie = {}
    for split in ("dev", "test"):
        shas = [s for s in par_commit if partage.get(s) == split]
        juges = []
        for sha in shas:
            c = commits[sha]
            produits = par_commit[sha]["produits"]
            complets = set(produits) == set(par_commit[sha]["attendus"])
            j = juger_commit(c, {ch: {"rendu": b["rendu"], "avant": b["avant"], "après": b["après"]} for ch, b in produits.items()},
                             avec_pytest=avec_pytest and complets) if produits else {}
            j["complet"] = complets
            juges.append(j)
        if not shas:
            continue
        avec_tests = [j for j in juges if j.get("pytest")]
        sortie[split] = {"commits": len(shas), "complets": sum(j["complet"] for j in juges),
                         "ast identique (commit)": sum(bool(j.get("ast identique (commit)")) for j in juges),
                         "bon fichier": sum(bool(j.get("bon fichier")) for j in juges),
                         "bonne fonction (tous les fichiers)": sum(all(f["bonne fonction"] for f in j["fichiers"].values()) for j in juges if j.get("fichiers")),
                         "pytest lancés": len(avec_tests), "pytest verts": sum(bool(j["pytest"]["ok"]) for j in avec_tests),
                         "pytest détails": [(j["sha"][:7], j["pytest"]["ok"], j["pytest"]["détail"]) for j in avec_tests][:60]}
    return sortie


def main() -> None:
    parser = argparse.ArgumentParser(description="les vrais commits comme tâches du pilote : le jeu, les références")
    parser.add_argument("--source", choices=("cortex", "commitpackft"), default="cortex")
    parser.add_argument("--splits", default="dev,test")
    parser.add_argument("--solveur", action="store_true", help="la borne haute : le solveur guidé par le message, qui connaît les opérations")
    parser.add_argument("--rien", action="store_true", help="la référence basse : ne rien changer")
    parser.add_argument("--plafond", action="store_true", help="pour Cortex : les vrais textes d'après posés par le juge (pytest)")
    parser.add_argument("--processus", type=int, default=12)
    parser.add_argument("--limite", type=int, default=None)
    parser.add_argument("--ops-max", type=int, default=None)
    parser.add_argument("--sans-pytest", action="store_true")
    parser.add_argument("--sortie", type=Path, default=None)
    arguments = parser.parse_args()
    debut = time.perf_counter()
    splits = set(arguments.splits.split(","))
    liste = taches(arguments.source, splits, arguments.ops_max, arguments.limite)
    print(f"{len(liste)} fichiers ({arguments.source}, {arguments.splits}) ; {time.perf_counter() - debut:.0f} s", flush=True)
    MESURES.mkdir(parents=True, exist_ok=True)
    if arguments.plafond:
        commits = commits_de_cortex()
        partage = partage_de_cortex()
        resume = {}
        for split in sorted(splits):
            shas = [s for s, p in partage.items() if p == split and commits[s].get("tests")]
            verts, details = 0, []
            for sha in shas:
                c = commits[sha]
                textes = {}
                for f in c["fichiers_py"]:
                    if f["statut"] == "M":
                        textes[f["chemin"]] = subprocess.run(["git", "show", f"{sha}:{f['chemin']}"], cwd=DEPOT, capture_output=True,
                                                             text=True, check=True).stdout
                r = pytest_du_commit(c, textes)
                verts += bool(r["ok"])
                details.append((sha[:7], r["ok"], r["détail"]))
                print(f"  {sha[:7]} {r['ok']} {r['détail']}", flush=True)
            resume[split] = {"commits avec tests": len(shas), "pytest verts (vrais textes d'après des fichiers M)": verts, "détails": details}
        nom = arguments.sortie or MESURES / f"pilote.commits-cortex.plafond.{arguments.splits.replace(',', '-')}.json"
        Path(nom).write_text(json.dumps(resume, ensure_ascii=False, indent=1), encoding="utf-8")
        print(json.dumps({s: {k: v for k, v in r.items() if k != "détails"} for s, r in resume.items()}, ensure_ascii=False, indent=1))
        return
    if arguments.rien:
        bilans = []
        for t in liste:
            p = t["paquet"]
            bilans.append({"id": t["id"], "split": t["split"], "sha": p["sha"], "chemin": p["chemin"], "message": p["message"], "niveau": "",
                           "pas": 0, "rendu": p["avant"], "avant": p["avant"], "après": p["apres"], **juger_fichier(p["avant"], p["avant"], p["apres"])})
        resume = {"référence": "ne rien changer", "fichiers": resumer_fichiers(bilans),
                  "commits": resumer_commits(bilans, arguments.source, not arguments.sans_pytest)}
        nom = arguments.sortie or MESURES / f"pilote.commits-{arguments.source}.rien.{arguments.splits.replace(',', '-')}.json"
        Path(nom).write_text(json.dumps(resume, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        print(json.dumps(resume, ensure_ascii=False, indent=1, default=str)[:4000])
        return
    if arguments.solveur:
        _ETAT["tk"] = module_takalaya()
        bilans, exclues = [], []
        with multiprocessing.get_context("fork").Pool(arguments.processus) as pool:
            for k, brut in enumerate(pool.imap(jouer_solveur, liste, chunksize=1)):
                b = pickle.loads(zlib.decompress(brut))
                if b.get("exclue"):
                    exclues.append((b["id"], b["exclue"]))
                    continue
                p = next(t["paquet"] for t in liste if t["id"] == b["id"])
                b["avant"], b["après"] = p["avant"], p["apres"]
                bilans.append(b)
                if (k + 1) % 100 == 0:
                    print(f"  {k + 1}/{len(liste)} · {time.perf_counter() - debut:.0f} s · ast identiques {sum(x['ast identique'] for x in bilans)}", flush=True)
        resume = {"référence": "le solveur guidé par le message (connaît les opérations)", "exclues": exclues,
                  "fichiers": resumer_fichiers(bilans), "commits": resumer_commits(bilans, arguments.source, not arguments.sans_pytest),
                  "secondes": round(time.perf_counter() - debut)}
        nom = arguments.sortie or MESURES / f"pilote.commits-{arguments.source}.solveur.{arguments.splits.replace(',', '-')}"
        Path(f"{nom}.json").write_text(json.dumps(resume, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        with open(f"{nom}.trajectoires.pkl", "wb") as f:
            pickle.dump(bilans, f)
        print(json.dumps(resume, ensure_ascii=False, indent=1, default=str)[:5000])


if __name__ == "__main__":
    main()
