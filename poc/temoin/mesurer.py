"""La mesure du témoin et des références basses, avec le protocole commun au pilote (rapport du témoin §0).

À quoi ça sert : donner, pour chaque système (« rien », « voisin », « plafond », « temoin-<taille> ») et chaque jeu (« cortex-dev »,
« cortex-test », « commitpackft-test »), les critères du protocole : pytest du commit vert, commit à arbre identique, fichier à arbre
identique, modification non vide qui compile ; et les mesures d'accompagnement (compile, bon fichier, bonne fonction, longueur).

Les systèmes :
- `rien` : le texte d'avant tel quel ;
- `voisin` : le commit de CommitPackFT train au message le plus proche (cosinus TF-IDF des mots), ses éditions (un seul morceau : le
  fichier entier) posées sur le fichier visé quand leur ancien s'y trouve ;
- `plafond` : le vrai texte d'après des fichiers `M` (pour le seul critère pytest : ce qu'un système qui n'écrit que ces fichiers peut
  atteindre) ;
- `temoin-<taille>` : `data/modeles/temoin-<taille>.pt`, génération gloutonne (`generer.py`).

Lancement : `cd poc && ../.venv/bin/python -m temoin.mesurer --systemes rien voisin plafond temoin-04m --pytest --deux-passes`.
Sorties : `data/mesures/temoin.resultats.json` (les chiffres, fusionnés système par système), `data/mesures/temoin.sorties-<système>.jsonl`
(par fichier : jeu, sha ou numéro, chemin, critères, empreinte du texte produit, éditions écrites).
"""

from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import math
import re
import shutil
import statistics
import subprocess
import tarfile
import tempfile
import time
from collections import Counter, defaultdict
from pathlib import Path

from temoin.editions import appliquer, arbre, editions_de_reference, lignes, plages_de_reference, unites_changees
from temoin.partage import CHEMIN_PARTAGE_COMMITPACKFT, CHEMIN_PARTAGE_COMMITS, JEUX_CODE, JEUX_TEMOIN, RACINE_POC

DEPOT = RACINE_POC.parent
MESURES = RACINE_POC / "data" / "mesures"
CHEMIN_RESULTATS = MESURES / "temoin.resultats.json"
TEMPORAIRE = JEUX_TEMOIN / "tmp"


def empreinte(texte: str) -> str:
    return hashlib.sha256(texte.encode("utf-8")).hexdigest()[:16]


# ═══════════════════════════════ les jeux ═══════════════════════════════

def fichiers_cortex(partie: str) -> list[dict]:
    """Les fichiers `M` des commits de Cortex d'une partie (« dev » ou « test ») : sha, chemin, message, avant, après."""
    from code_python.jeu_operations import paquets_git
    shas = {c["sha"] for c in json.loads(CHEMIN_PARTAGE_COMMITS.read_text())[partie]}
    return [p for p in paquets_git() if p["sha"] in shas]


def fichiers_commitpackft_test() -> tuple[list[dict], dict]:
    """Les fichiers du test de CommitPackFT mesurés : analysables par Python 3.13 (`niveau` du jeu des opérations), et pas le doublon
    exact (même avant, même après) d'un fichier du train — un même commit vu dans deux copies d'un dépôt sous deux noms."""
    from temoin.jeu import paquets_commitpackft
    partage = json.loads(CHEMIN_PARTAGE_COMMITPACKFT.read_text())
    niveaux = {}
    for ligne in (JEUX_CODE / "operations_commitpackft.jsonl").open(encoding="utf-8"):
        d = json.loads(ligne)
        niveaux[d["numero"]] = d["niveau"]
    train = {empreinte(p["avant"] + "\0" + p["apres"]) for p in paquets_commitpackft(set(partage["train"]))}
    test = paquets_commitpackft(set(partage["test"]))
    bilan = Counter()
    gardes = []
    for p in test:
        if niveaux.get(p["numero"]) == "non analysable" or arbre(p["apres"]) is None or arbre(p["avant"]) is None:
            bilan["non analysables"] += 1
        elif empreinte(p["avant"] + "\0" + p["apres"]) in train:
            bilan["doublons du train"] += 1
        else:
            gardes.append(p)
    bilan["mesurés"] = len(gardes)
    return gardes, dict(bilan)


def charger_jeux(noms: list[str]) -> tuple[dict[str, list[dict]], dict]:
    jeux, notes = {}, {}
    for nom in noms:
        if nom.startswith("cortex-"):
            jeux[nom] = fichiers_cortex(nom.split("-", 1)[1])
        else:
            jeux[nom], notes[nom] = fichiers_commitpackft_test()
    return jeux, notes


# ═══════════════════════════════ le voisin le plus proche ═══════════════════════════════

MOT = re.compile(r"\w+", re.U)


class Voisin:
    """Le plus proche voisin par le message : TF-IDF des mots (minuscules), cosinus ; égalité → le plus petit numéro.

    Exemple : « Add fuel-download to installed scripts » trouve le commit du train dont le message partage le plus de mots rares."""

    def __init__(self):
        from temoin.jeu import paquets_commitpackft
        partage = json.loads(CHEMIN_PARTAGE_COMMITPACKFT.read_text())
        self.train = sorted(paquets_commitpackft(set(partage["train"])), key=lambda p: p["numero"])
        documents = [Counter(MOT.findall(p["message"].lower())) for p in self.train]
        frequence = Counter(m for d in documents for m in d)
        n = len(documents)
        self.idf = {m: math.log((1 + n) / (1 + f)) + 1 for m, f in frequence.items()}
        self.index = defaultdict(list)
        for i, d in enumerate(documents):
            v = {m: c * self.idf[m] for m, c in d.items()}
            norme = math.sqrt(sum(x * x for x in v.values())) or 1.0
            for m, x in v.items():
                self.index[m].append((i, x / norme))

    def chercher(self, message: str) -> dict | None:
        d = Counter(MOT.findall(message.lower()))
        v = {m: c * self.idf[m] for m, c in d.items() if m in self.idf}
        norme = math.sqrt(sum(x * x for x in v.values())) or 1.0
        scores = defaultdict(float)
        for m, x in v.items():
            for i, y in self.index[m]:
                scores[i] += x / norme * y
        if not scores:
            return None
        i = min(scores, key=lambda k: (-scores[k], k))
        return {**self.train[i], "score": scores[i]}

    def produire(self, fichier: dict) -> tuple[str, dict]:
        voisin = self.chercher(fichier["message"])
        if voisin is None:
            return fichier["avant"], {"voisin": None}
        n = len(lignes(voisin["avant"]))
        ref = editions_de_reference(voisin["avant"], voisin["apres"], [(0, n)])
        editions = [e for es in ref.par_morceau for e in es]
        texte, bilan = appliquer(fichier["avant"], [(0, len(lignes(fichier["avant"])))], [editions])
        return texte, {"voisin": voisin["numero"], "message du voisin": voisin["message"], "score": round(voisin["score"], 3),
                       "éditions": len(editions), "appliquées": bilan.appliquees, "introuvables": bilan.introuvables}


# ═══════════════════════════════ pytest ═══════════════════════════════

def git(*arguments: str, binaire: bool = False):
    return subprocess.run(["git", *arguments], cwd=DEPOT, capture_output=True, text=not binaire, check=True).stdout


def commits_avec_tests() -> dict[str, dict]:
    """sha → {parent, cibles pytest (relatives à poc/), fichiers de test (chemins depuis la racine)}."""
    sortie = {}
    for ligne in (JEUX_CODE / "modifications_git.jsonl").open(encoding="utf-8"):
        c = json.loads(ligne)
        if not c.get("tests"):
            continue
        cibles = []
        for t in c["tests"]:
            cibles += t["commande"].split("pytest -q ", 1)[1].split()
        fichiers = sorted({"poc/" + x.split("::")[0] for x in cibles})
        sortie[c["sha"]] = {"parent": c["parent"], "cibles": cibles, "fichiers de test": fichiers}
    return sortie


def lancer_pytest(sha: str, commit: dict, produits: dict[str, str] | None, delai: int = 600) -> dict:
    """Les tests du commit dans une copie de `poc/` à l'état d'avant (`git archive parent poc`), où sont posés les fichiers produits
    (`produits` : chemin depuis la racine → texte), puis les fichiers de test nommés par la commande, pris à l'état d'après.
    `produits` None : l'état d'après entier (`git archive sha poc`, le plafond du commit entier)."""
    TEMPORAIRE.mkdir(parents=True, exist_ok=True)
    dossier = Path(tempfile.mkdtemp(prefix=f"pytest-{sha[:7]}-", dir=TEMPORAIRE))
    try:
        archive = git("archive", commit["parent"] if produits is not None else sha, "poc", binaire=True)
        (dossier / "poc.tar").write_bytes(archive)
        with tarfile.open(dossier / "poc.tar") as tar:
            tar.extractall(dossier, filter="data")
        if produits is not None:
            for chemin, texte in produits.items():
                (dossier / chemin).parent.mkdir(parents=True, exist_ok=True)
                (dossier / chemin).write_text(texte, encoding="utf-8")
            for chemin in commit["fichiers de test"]:
                (dossier / chemin).parent.mkdir(parents=True, exist_ok=True)
                (dossier / chemin).write_bytes(git("show", f"{sha}:{chemin}", binaire=True))
        try:
            p = subprocess.run([str(DEPOT / ".venv" / "bin" / "python"), "-m", "pytest", "-q", "-p", "no:cacheprovider", *commit["cibles"]],
                               cwd=dossier / "poc", capture_output=True, text=True, timeout=delai)
            fin = (p.stdout.strip().splitlines() or [p.stderr[-200:]])[-1]
            vert = p.returncode == 0
        except subprocess.TimeoutExpired:
            fin, vert = f"plus de {delai} s", False
    finally:
        shutil.rmtree(dossier, ignore_errors=True)
    return {"vert": vert, "pytest": fin[-200:]}


class Juge:
    """Les lancements de pytest, en parallèle, gardés par (sha, empreinte des fichiers produits) : deux systèmes qui rendent les mêmes
    textes (par exemple « rien » et un témoin qui ne change rien) ne relancent pas les tests."""

    def __init__(self, ouvriers: int = 8):
        self.commits = commits_avec_tests()
        self.cache: dict = {}
        self.ouvriers = ouvriers

    def juger(self, demandes: list[tuple[str, dict[str, str] | None]]) -> list[dict]:
        cles = [(sha, None if p is None else tuple(sorted((c, empreinte(t)) for c, t in p.items()))) for sha, p in demandes]
        a_faire = {}
        for cle, (sha, p) in zip(cles, demandes):
            if cle not in self.cache and cle not in a_faire:
                a_faire[cle] = (sha, p)
        with concurrent.futures.ThreadPoolExecutor(self.ouvriers) as pool:
            futurs = {cle: pool.submit(lancer_pytest, sha, self.commits[sha], p) for cle, (sha, p) in a_faire.items()}
            for cle, f in futurs.items():
                self.cache[cle] = f.result()
        return [self.cache[cle] for cle in cles]


# ═══════════════════════════════ les critères ═══════════════════════════════

def juger_fichier(fichier: dict, texte: str) -> dict:
    """Les critères d'un fichier produit : compile, arbre identique, changé, faible (changé et compile), bonne fonction (au moins une
    unité changée est une unité de la référence), précision des unités, lignes d'avant changées."""
    a_produit = arbre(texte)
    a_apres = arbre(fichier["apres"])
    reference = unites_changees(fichier["avant"], plages_de_reference(fichier["avant"], fichier["apres"]))
    plages = plages_de_reference(fichier["avant"], texte)
    touchees = unites_changees(fichier["avant"], plages) if texte != fichier["avant"] else set()
    return {"compile": a_produit is not None, "arbre identique": a_produit is not None and a_produit == a_apres,
            "changé": texte != fichier["avant"], "faible": texte != fichier["avant"] and a_produit is not None,
            "bonne fonction": bool(touchees & reference), "unités touchées": len(touchees),
            "unités justes": len(touchees & reference), "lignes changées": sum(max(1, b - a) for a, b in plages) if touchees else 0,
            "texte identique": texte == fichier["apres"]}


def resumer(lignes_jeu: list[dict], verdicts_pytest: dict[str, dict] | None) -> dict:
    """Les chiffres d'un système sur un jeu : par fichier, puis par commit (Cortex)."""
    n = len(lignes_jeu)
    somme = lambda cle: sum(1 for l in lignes_jeu if l[cle])
    touchees = sum(l["unités touchées"] for l in lignes_jeu)
    sortie = {"fichiers": n, "fichier à arbre identique": somme("arbre identique"), "texte identique": somme("texte identique"),
              "faible (changé et compile)": somme("faible"), "compile": somme("compile"), "changé (bon fichier)": somme("changé"),
              "bonne fonction": somme("bonne fonction"),
              "unités touchées justes / touchées": [sum(l["unités justes"] for l in lignes_jeu), touchees],
              "jetons écrits (médiane, total)": [statistics.median([l.get("jetons écrits", 0) for l in lignes_jeu]) if n else 0,
                                                 sum(l.get("jetons écrits", 0) for l in lignes_jeu)],
              "lignes d'avant changées (médiane des changés)": statistics.median([l["lignes changées"] for l in lignes_jeu if l["changé"]])
              if somme("changé") else 0}
    par_commit = defaultdict(list)
    for l in lignes_jeu:
        if "sha" in l:
            par_commit[l["sha"]].append(l)
    if par_commit:
        sortie["commits"] = len(par_commit)
        sortie["commit à arbre identique"] = sum(all(x["arbre identique"] for x in ls) for ls in par_commit.values())
        sortie["commit : tous ses fichiers changés"] = sum(all(x["changé"] for x in ls) for ls in par_commit.values())
    if verdicts_pytest is not None:
        sortie["pytest vert"] = [sum(v["vert"] for v in verdicts_pytest.values()), len(verdicts_pytest)]
    return sortie


# ═══════════════════════════════ le tout ═══════════════════════════════

_TOK = None


def plafond_de_la_forme(fichier: dict) -> tuple[str, dict]:
    """Ce qu'écrirait un témoin parfait dans la forme du témoin (§0.5) : les éditions de référence de chaque morceau, sauf celles d'un
    morceau où elles dépassent la fenêtre de 2 048 jetons (le modèle serait coupé avant `<fin>` : sortie mal formée, rien n'est posé)."""
    global _TOK
    from temoin.editions import FENETRE
    from temoin.jeu import charger_tokeniseur, entree, morceaux_du_fichier, sortie
    if _TOK is None:
        _TOK = charger_tokeniseur()
    morceaux, ids = morceaux_du_fichier(_TOK, fichier["avant"])
    ref = editions_de_reference(fichier["avant"], fichier["apres"], morceaux)
    gardees, coupes = [], 0
    for i, editions in zip(ids, ref.par_morceau):
        tient = len(entree(_TOK, fichier["chemin"], fichier["message"], i)) + len(sortie(_TOK, editions)) <= FENETRE
        gardees.append(editions if tient else [])
        coupes += not tient
    texte, _ = appliquer(fichier["avant"], morceaux, gardees)
    return texte, {"morceaux coupés": coupes}


def produire_systeme(systeme: str, fichiers: list[dict], voisin: Voisin | None, generateur=None) -> list[tuple[str, dict]]:
    """(texte produit, détails) pour chaque fichier."""
    if systeme == "rien":
        return [(f["avant"], {}) for f in fichiers]
    if systeme == "plafond":
        return [(f["apres"], {}) for f in fichiers]
    if systeme == "voisin":
        return [voisin.produire(f) for f in fichiers]
    if systeme == "plafond-forme":
        return [plafond_de_la_forme(f) for f in fichiers]
    from temoin.generer import produire
    produits = produire(generateur, fichiers)
    return [(p.texte, {"jetons écrits": p.jetons_ecrits, "morceaux": p.morceaux, "éditions": p.editions, "mal formées": p.mal_formes,
                       "appliquées": p.appliquees, "introuvables": p.introuvables, "chevauchées": p.chevauchees}) for p in produits]


def ecrire_resultats(resultats: dict, systeme: str) -> None:
    """Fusionne les chiffres de ce système dans le fichier tel qu'il est sur le disque (une autre mesure a pu y écrire entre-temps)."""
    sur_disque = json.loads(CHEMIN_RESULTATS.read_text()) if CHEMIN_RESULTATS.exists() else {}
    for cle in ("notes", "plafond du commit entier"):
        if cle in resultats:
            sur_disque[cle] = resultats[cle]
    sur_disque[systeme] = resultats[systeme]
    CHEMIN_RESULTATS.write_text(json.dumps(sur_disque, ensure_ascii=False, indent=1), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="la mesure du témoin")
    parser.add_argument("--systemes", nargs="+", default=["rien", "voisin", "plafond"])
    parser.add_argument("--jeux", nargs="+", default=["cortex-dev", "cortex-test", "commitpackft-test"])
    parser.add_argument("--pytest", action="store_true")
    parser.add_argument("--deux-passes", action="store_true")
    parser.add_argument("--lot", type=int, default=64)
    parser.add_argument("--ouvriers", type=int, default=8)
    arguments = parser.parse_args()
    jeux, notes = charger_jeux(arguments.jeux)
    voisin = Voisin() if "voisin" in arguments.systemes else None
    juge = Juge(arguments.ouvriers) if arguments.pytest else None
    resultats = json.loads(CHEMIN_RESULTATS.read_text()) if CHEMIN_RESULTATS.exists() else {}
    resultats.setdefault("notes", {}).update(notes)
    if juge is not None and "plafond du commit entier" not in resultats:
        verdicts = juge.juger([(sha, None) for sha in sorted(juge.commits)])
        resultats["plafond du commit entier"] = {"vert": sum(v["vert"] for v in verdicts), "commits": len(verdicts),
                                                 "rouges": [{"sha": sha[:7], **v} for sha, v in zip(sorted(juge.commits), verdicts)
                                                            if not v["vert"]]}
    for systeme in arguments.systemes:
        generateur = None
        if systeme.startswith("temoin-"):
            from temoin.generer import Generateur
            generateur = Generateur(RACINE_POC / "data" / "modeles" / f"{systeme}.pt", lot=arguments.lot)
        debut = time.time()
        with (MESURES / f"temoin.sorties-{systeme}.jsonl").open("w", encoding="utf-8") as sortie_fichiers:
            for nom, fichiers in jeux.items():
                t0 = time.time()
                produits = produire_systeme(systeme, fichiers, voisin, generateur)
                secondes = round(time.time() - t0, 1)
                identiques = None
                if arguments.deux_passes and generateur is not None:
                    seconde = produire_systeme(systeme, fichiers, voisin, generateur)
                    identiques = sum(empreinte(a[0]) == empreinte(b[0]) and a[1].get("éditions") == b[1].get("éditions")
                                     for a, b in zip(produits, seconde))
                lignes_jeu = []
                for f, (texte, details) in zip(fichiers, produits):
                    ligne = {"jeu": nom, **({"sha": f["sha"]} if "sha" in f else {"numero": f["numero"]}), "chemin": f["chemin"],
                             **juger_fichier(f, texte), "empreinte": empreinte(texte),
                             **{k: v for k, v in details.items()}}
                    lignes_jeu.append(ligne)
                    sortie_fichiers.write(json.dumps(ligne, ensure_ascii=False) + "\n")
                verdicts = None
                if juge is not None and nom.startswith("cortex-"):
                    par_commit = defaultdict(dict)
                    for f, (texte, _) in zip(fichiers, produits):
                        par_commit[f["sha"]][f["chemin"]] = texte
                    shas = [sha for sha in sorted(par_commit) if sha in juge.commits]
                    verdicts = dict(zip(shas, juge.juger([(sha, par_commit[sha]) for sha in shas])))
                    for l in lignes_jeu:
                        if l.get("sha") in verdicts:
                            l["pytest"] = verdicts[l["sha"]]
                resume = resumer(lignes_jeu, verdicts)
                resume["secondes de production"] = secondes
                if identiques is not None:
                    resume["deux passes identiques"] = [identiques, len(fichiers)]
                if verdicts is not None:
                    resume["pytest verts (sha)"] = sorted(sha[:7] for sha, v in verdicts.items() if v["vert"])
                resultats.setdefault(systeme, {})[nom] = resume
                print(systeme, nom, json.dumps(resume, ensure_ascii=False), flush=True)
        resultats[systeme]["secondes"] = round(time.time() - debut, 1)
        if generateur is not None:
            from temoin.reseau import nombre_de_parametres
            resultats[systeme]["paramètres"] = nombre_de_parametres(generateur.reseau)
        ecrire_resultats(resultats, systeme)


if __name__ == "__main__":
    main()
