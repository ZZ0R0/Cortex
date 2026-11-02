"""Le réessai filtré par les tests sur les vrais commits (PLAN-REFLEXION §26) : la borne, K essais dans K versions, le filtre, le juge.

À quoi ça sert : le pilote à graphe corrigé (F2 c3, `pilote-commits-graphe-c3-g2m.pt`) va au bon endroit d'un commit 80 à 90 fois sur 100
mais écrit une valeur fausse ; sur les 100 commits de Cortex : 0 pytest vert sur 84, 0 arbre identique sur 100. Le dépôt a un filtre exact
(ses tests) et takalaya sait ouvrir K versions pour K essais (`reflexion.environnement.branche`, P4 §5) : ce module mesure ce qu'un
RÉESSAI gagne — K trajectoires tirées à température T, chacune dans sa version, un filtre sur chacune, la première verte gardée — et
d'abord sa BORNE : les fichiers dont toutes les valeurs neuves sont parmi les candidats que le pilote peut pointer.

**La borne (`borne_d_un_fichier`).** Une valeur neuve est un texte qu'un commit écrit dans un nœud qu'il crée (`code_texte.valeurs_neuves` :
le `nom` d'une variable, le `texte` d'un littéral ou d'un commentaire, le `module` d'un import). Le pilote typé (`code_typee.ConstructeurTypee`)
pointe une valeur parmi cinq origines : les mots du message (`'1.0.3'` pour « Change version number to '1.0.3' »), les identifiants et les
littéraux du fichier d'avant, les noms natifs (`len`, `None`), un attribut d'un module de la bibliothèque standard que le fichier importe
(`logging.getLogger`) ou un nom de module connu cité dans le message. Tout le reste s'écrit lettre à lettre (⟨texte⟩) : c'est là que le
réessai ne peut rien. Exemple : « Set default logging level to INFO » sur `level=logging.DEBUG` → la valeur neuve `INFO` est un mot du
message : fichier couvert ; « Print out errors to log. » qui ajoute `log = logging.getLogger(__name__)` → `log` est un nom nouveau,
`getLogger` est dans `dir(logging)` : fichier non couvert (une valeur hors des origines).

**K essais (`jouer`).** Pour un fichier d'un commit : le monde du fichier d'avant (`code_commits.monde_de_la_tache`), puis pour i < K une
version `branche(env, i)` (0,1 ms ; le module gelé n'a pas `fork_version` : la version part vide, la tâche est à sa racine), une trajectoire du
pilote dont chaque choix est tiré (`code_renforcer.tireur`, graine (id, « tirage », i), softmax des scores à T), le fichier rendu par cette
version, la version jetée. Le FILTRE : Cortex — pytest du commit (`code_commits.pytest_du_commit`) avec ce fichier rendu et les AUTRES fichiers
`M` du commit à leur texte d'après (le filtre d'un fichier ne voit jamais le texte d'après de CE fichier ; 78 des 84 commits avec tests ont
plusieurs fichiers : sans cette convention le filtre d'un fichier seul serait rouge par construction) ; CommitPackFT — aucun test : le filtre
est « compile et diffère de l'avant », dit tel quel. Les K essais sont tous joués et tous filtrés : les courbes K = 1, 2, 4, 8 se lisent sur
la même mesure (les graines sont par i), « première verte gardée » = le premier i < K dont le filtre est vert, sinon l'essai 0.
Le JUGE (jamais le filtre) : l'arbre `ast` du fichier gardé identique au texte d'après ; pour un commit de Cortex, pytest avec TOUS ses
fichiers gardés posés ensemble (sans texte d'après) ET tous les arbres identiques. Une COÏNCIDENCE : filtre vert, arbre différent. Le
filtre AVEUGLE d'un fichier : pytest vert avec le fichier d'avant inchangé (les tests du commit ne couvrent pas ce fichier) : là le filtre
ne sépare rien, compté à part.

Lancement : `cd poc && ./lancer.sh ../.venv/bin/python -m pilote.code_kessais --borne` (la borne, 2 min) ;
`… -m pilote.code_kessais --modele data/modeles/pilote-commits-graphe-c3-g2m.pt --source cortex --k 8 --temperature 0.7 --processus 6`
(sorties `data/mesures/pilote.kessais-<modèle>.<source>.k8-t0.7.<splits>.{json,trajectoires.pkl}`).
"""

from __future__ import annotations

import argparse
import builtins
import hashlib
import json
import multiprocessing
import os
import pickle
import re
import time
import warnings
import zlib
from collections import Counter
from pathlib import Path

from pilote import code_commits
from pilote.code_commits import MESURES, RACINE_POC

_ETAT: dict = {}
ORIGINES_DE_LA_BORNE = ("message", "fichier", "natif", "bibliothèque", "aucune")
NATIFS = frozenset(dir(builtins))
NOMBRE = re.compile(r"^-?\d+(\.\d+)?$")
K_MESURES = (1, 2, 4, 8)


# ═══════════════════════════════ 1. la borne ═══════════════════════════════

def modules_de_la_bibliotheque(avant: str) -> list[str]:
    """Les modules de la bibliothèque standard que le fichier d'avant importe (`import os.path`, `from logging import getLogger` → `logging`),
    dans l'ordre du texte."""
    import ast
    from pilote.code_typee import modules_connus
    connus = modules_connus().get("bibliothèque standard", frozenset())
    sortie: list[str] = []
    try:
        racine = ast.parse(avant)
    except (SyntaxError, ValueError):
        return sortie
    for n in ast.walk(racine):
        noms = [a.name for a in n.names] if isinstance(n, ast.Import) else [n.module] if isinstance(n, ast.ImportFrom) and n.module else []
        for nom in noms:
            if nom.split(".")[0] in connus and nom not in sortie:
                sortie.append(nom)
    return sortie


def attributs_de_la_bibliotheque(modules: list[str]) -> frozenset[str]:
    """L'union des `dir()` des modules importés (ce que le pilote typé propose comme attribut d'un module : `code_typee.attributs_de_module`)."""
    from pilote.code_typee import attributs_de_module
    sortie: set[str] = set()
    for m in modules:
        attrs = attributs_de_module(m)
        if attrs:
            sortie |= set(attrs)
    return frozenset(sortie)


def origine_d_une_valeur(cle: str, type_: str, valeur: str, mots: set[str], idents: set[str], lits: set[str], attrs: frozenset[str],
                         modules_connus: frozenset[str]) -> str:
    """L'origine par laquelle le pilote typé pourrait POINTER une valeur neuve, la première qui la couvre : « message » (un mot du message,
    nu ou entre guillemets pour un littéral de chaîne), « fichier » (un identifiant ou un littéral du fichier d'avant), « natif » (un nom
    de `builtins`), « bibliothèque » (un attribut d'un module standard importé ; un module connu cité dans le message), « aucune »."""
    corps = valeur[1:-1] if len(valeur) >= 2 and valeur[0] in "'\"" and valeur[-1] == valeur[0] else None
    if valeur in mots or (corps is not None and corps in mots):
        return "message"
    if valeur in idents or valeur in lits or (corps is not None and corps in {l[1:-1] for l in lits if len(l) >= 2}):
        return "fichier"
    if cle in ("nom", "nom_neuf", "nom_cherché") and valeur in NATIFS:
        return "natif"
    if cle in ("nom", "nom_neuf") and type_ in ("attribut", "nom", "nom_importé", "argument_nommé") and valeur in attrs:
        return "bibliothèque"
    if (cle == "module" or type_ == "nom_importé") and valeur.split(".")[0] in modules_connus and any(m.lower() == valeur.lower() for m in mots):
        return "bibliothèque"
    return "aucune"


def borne_d_un_fichier(message: str, avant: str, ops: list[dict]) -> dict:
    """Les valeurs neuves d'un fichier classées par origine pointable ; `couvert` quand toutes le sont (le plafond du réessai). Exemple :
    « Change version to 1.0.0.dev4 » et `version='1.0.0.dev3'` → la valeur `'1.0.0.dev4'` : le mot du message `1.0.0.dev4`, entre guillemets,
    est la valeur : « message », couvert."""
    from pilote.code_demande import MOT
    from pilote.code_texte import identifiants_du_texte, litteraux_du_texte, valeurs_neuves
    from pilote.code_typee import modules_connus
    mots = set(MOT.findall(message or "")) | set(code_commits.mots_du_message(message or ""))
    # les morceaux du message à une frontière de mot avec leurs points (« 1.0.3 », « os.path ») : le pilote les voit comme pièces
    mots |= set(re.findall(r"[A-Za-z0-9_][A-Za-z0-9_.]*[A-Za-z0-9_]", message or ""))
    idents, lits = identifiants_du_texte(avant), litteraux_du_texte(avant)
    modules = modules_de_la_bibliotheque(avant)
    attrs = attributs_de_la_bibliotheque(modules)
    connus = modules_connus().get("bibliothèque standard", frozenset()) | modules_connus().get("installés", frozenset())
    valeurs = valeurs_neuves(ops)
    classes = Counter()
    manquantes = []
    for cle, type_, valeur in valeurs:
        o = origine_d_une_valeur(cle, type_, valeur, mots, idents, lits, attrs, connus)
        classes[o] += 1
        if o == "aucune" and len(manquantes) < 12:
            manquantes.append((cle, type_, valeur[:60]))
    return {"valeurs neuves": len(valeurs), "par origine": dict(classes), "couvert": classes["aucune"] == 0, "manquantes": manquantes,
            "sans message": classes["message"] == 0 and len(valeurs) > 0}


def operations_de_cortex() -> dict[tuple[str, str], list[dict]]:
    sortie = {}
    for ligne in (code_commits.JEUX_CODE / "operations_git.jsonl").open(encoding="utf-8"):
        o = json.loads(ligne)
        sortie[(o["sha"], o["chemin"])] = o.get("operations") or []
    return sortie


def operations_de_commitpackft(numeros: set[int]) -> dict[int, list[dict]]:
    sortie = {}
    for ligne in (code_commits.JEUX_CODE / "operations_commitpackft.jsonl").open(encoding="utf-8"):
        o = json.loads(ligne)
        if o["numero"] in numeros:
            sortie[o["numero"]] = o.get("operations") or []
    return sortie


def commits_simples_de_commitpackft(splits: set[str], ops_max: int | None = None) -> list[dict]:
    """Les fichiers « simples stricts » de CommitPackFT (le critère du témoin, `temoin.mesurer_taches.classer_fichier` : toutes les valeurs
    neuves sont un mot du message ou un identifiant / littéral du fichier d'avant) dont l'arbre `ast` change — le sous-ensemble des 310 du
    rapport du témoin, recalculé (le rapport ne garde pas la liste)."""
    from temoin.mesurer_taches import classer_fichier
    paquets = code_commits.paquets_de_commitpackft(splits, ops_max)
    ops = operations_de_commitpackft({p["numero"] for p in paquets})
    sortie = []
    for p in paquets:
        c = classer_fichier(p["message"], p["avant"], ops.get(p["numero"], []))
        if c["simple strict"] and code_commits.arbre(p["avant"]) != code_commits.arbre(p["apres"]):
            sortie.append({**p, "classe": c})
    return sortie


def borne(source: str, splits: set[str], paquets: list[dict] | None = None) -> dict:
    """La borne sur une source : par côté, les fichiers couverts, les valeurs par origine, et pour Cortex les commits dont tous les fichiers
    `M` sont couverts (ceux que le réessai pourrait rendre « arbre identique » et verts)."""
    if paquets is None:
        paquets = code_commits.paquets_de_cortex(splits) if source == "cortex" else commits_simples_de_commitpackft(splits)
    ops = operations_de_cortex() if source == "cortex" else operations_de_commitpackft({p["numero"] for p in paquets})
    fichiers = []
    for p in paquets:
        o = ops.get((p["sha"], p["chemin"]) if source == "cortex" else p["numero"], [])
        b = borne_d_un_fichier(p["message"], p["avant"], o)
        fichiers.append({"id": f"commit:{p['sha'][:7]}:{p['chemin']}", "sha": p["sha"], "chemin": p["chemin"], "split": p["split"],
                         "message": p["message"][:120], **b})
    sortie = {"source": source, "fichiers": fichiers}
    for split in sorted(splits) + ["tout"]:
        fs = [f for f in fichiers if split == "tout" or f["split"] == split]
        par_origine = Counter()
        for f in fs:
            par_origine.update(f["par origine"])
        sortie[split] = {"fichiers": len(fs), "couverts": sum(f["couvert"] for f in fs),
                         "couverts sans valeur neuve": sum(f["couvert"] and f["valeurs neuves"] == 0 for f in fs),
                         "valeurs neuves": sum(par_origine.values()), "valeurs par origine": dict(par_origine),
                         "fichiers à une seule valeur manquante": sum(f["par origine"].get("aucune", 0) == 1 for f in fs)}
        if source == "cortex":
            commits = code_commits.commits_de_cortex()
            par_commit: dict[str, list] = {}
            for f in fs:
                par_commit.setdefault(f["sha"], []).append(f)
            sortie[split]["commits"] = len(par_commit)
            sortie[split]["commits entièrement couverts"] = sorted(s[:7] for s, l in par_commit.items() if all(f["couvert"] for f in l))
            sortie[split]["commits entièrement couverts avec tests"] = sorted(s[:7] for s, l in par_commit.items()
                                                                              if all(f["couvert"] for f in l) and commits[s].get("tests"))
    return sortie


# ═══════════════════════════════ 2. K essais filtrés ═══════════════════════════════

def empreinte(texte: str) -> str:
    return hashlib.sha256(texte.encode("utf-8")).hexdigest()[:16]


def filtre_cortex(commit: dict, chemin: str, rendu: str, apres_des_autres: dict[str, str], cache: dict) -> dict:
    """Le filtre d'un fichier de Cortex : pytest du commit avec ce rendu posé et les autres fichiers `M` à leur texte d'après ; un rendu
    qui ne compile pas est rouge sans pytest ; un rendu déjà filtré (même texte) reprend son verdict."""
    e = empreinte(rendu)
    if e in cache:
        return {**cache[e], "en cache": True}
    if code_commits.arbre(rendu) is None:
        r = {"ok": False, "détail": "ne compile pas", "secondes": 0.0, "pytest": False}
    else:
        r = {**pytest_en_cache(commit, {**apres_des_autres, chemin: rendu}), "pytest": True}
    cache[e] = r
    return r


def pytest_en_cache(commit: dict, textes: dict[str, str]) -> dict:
    """`code_commits.pytest_du_commit`, avec un cache sur disque partagé entre les lancements (`CORTEX_KESSAIS_CACHE`, un fichier JSON par
    (commit, textes posés)) : deux températures qui rendent le même fichier ne relancent pas pytest. Le verdict lu porte `"en cache disque"`."""
    dossier = Path(os.environ["CORTEX_KESSAIS_CACHE"]) if os.environ.get("CORTEX_KESSAIS_CACHE") else None
    cle = commit["sha"][:12] + "-" + empreinte("\0".join(f"{c}\1{t}" for c, t in sorted(textes.items())))
    if dossier is not None and (dossier / f"{cle}.json").exists():
        return {**json.loads((dossier / f"{cle}.json").read_text(encoding="utf-8")), "en cache disque": True}
    r = code_commits.pytest_du_commit(commit, textes)
    if dossier is not None:
        dossier.mkdir(parents=True, exist_ok=True)
        provisoire = dossier / f"{cle}.{os.getpid()}.provisoire"
        provisoire.write_text(json.dumps(r, ensure_ascii=False), encoding="utf-8")
        provisoire.rename(dossier / f"{cle}.json")
    return r


def filtre_compile(rendu: str, avant: str) -> dict:
    """Le filtre sans tests (CommitPackFT) : le rendu compile et diffère de l'avant."""
    compile_ = code_commits.arbre(rendu) is not None
    return {"ok": compile_ and rendu != avant, "détail": "compile et diffère" if compile_ and rendu != avant else
            ("ne compile pas" if not compile_ else "identique à l'avant"), "secondes": 0.0, "pytest": False}


def resume_d_une_trajectoire(bilan: dict) -> dict:
    """Ce qu'on garde d'une trajectoire pour la lecture et le critique : les actions (texte court), les retours (verdict), les sortes."""
    pas = bilan.get("trajectoire", [])
    return {"actions": [p["action"][:160] for p in pas], "retours": [p["retour"][:60] for p in pas], "sortes": [p.get("sorte") for p in pas],
            "profondeurs": [p.get("profondeur", 0) for p in pas], "pas": bilan.get("pas", len(pas)), "verdict rendu": bilan.get("verdict rendu"),
            "hors du masque": bilan.get("hors du masque", 0), "refusées": bilan.get("refusées", 0), "impasse": bilan.get("impasse"),
            "exception": bilan.get("exception"), "secondes": bilan.get("secondes", 0.0), "profondeur max": bilan.get("profondeur max", 0)}


def jouer(tache: dict) -> bytes:
    """Un fichier d'un commit : K trajectoires tirées dans K versions, chacune rendue, filtrée, jugée ; rend le bilan (pickle compressé)."""
    import torch
    from reflexion.environnement import Environnement
    torch.set_num_threads(1)
    warnings.simplefilter("ignore", SyntaxWarning)
    code_commits.installer_controle_neutre()
    pilote, K, T = _ETAT["pilote"], _ETAT["k"], _ETAT["température"]
    p = tache["paquet"]
    debut = time.perf_counter()
    try:
        monde, preparee = code_commits.monde_de_la_tache(_ETAT["tk"], tache)
    except Exception as e:  # noqa: BLE001 — un rejeu sans texte d'après : écartée, comptée
        return zlib.compress(pickle.dumps({"id": tache["id"], "split": tache["split"], "exclue": f"{type(e).__name__}: {str(e)[:200]}"}))
    source = tache.get("source")
    commit = _ETAT["commits"].get(p["sha"]) if source == "cortex" else None
    apres_des_autres = {c: t for c, t in _ETAT.get("apres", {}).get(p["sha"], {}).items() if c != p["chemin"]} if commit else {}
    avec_pytest = bool(commit and commit.get("tests"))
    cache: dict = {}
    essais = []
    env = Environnement(monde, preparee)
    try:
        aveugle = None
        if avec_pytest:                                        # le filtre aveugle : le fichier inchangé passe-t-il déjà ?
            aveugle = filtre_cortex(commit, p["chemin"], p["avant"], apres_des_autres, cache)
        for i in range(K):
            t0 = time.perf_counter()
            resume, rendu, journal_lp = essai_isole(env, monde, tache, i, pilote, T, p["avant"])
            t1 = time.perf_counter()
            juge = code_commits.juger_fichier(rendu, p["avant"], p["apres"])
            if avec_pytest:
                filtre = filtre_cortex(commit, p["chemin"], rendu, apres_des_autres, cache)
            elif source == "cortex":
                filtre = {"ok": None, "détail": "commit sans tests", "secondes": 0.0, "pytest": False}
            else:
                filtre = filtre_compile(rendu, p["avant"])
            essais.append({"i": i, **resume, "rendu": rendu, "juge": juge, "filtre": filtre, "log-probas": journal_lp,
                           "secondes jeu": round(t1 - t0, 2), "secondes filtre": round(time.perf_counter() - t1, 2),
                           "bonne fonction": bool(code_commits.unites_changees(p["avant"], rendu) & code_commits.unites_changees(p["avant"], p["apres"]))})
    finally:
        env.fermer()
    return zlib.compress(pickle.dumps({"id": tache["id"], "split": tache["split"], "source": source, "sha": p["sha"], "chemin": p["chemin"],
                                       "message": p["message"], "avant": p["avant"], "après": p["apres"], "niveau": preparee["niveau"],
                                       "opérations": preparee["operations"], "avec pytest": avec_pytest, "filtre aveugle": aveugle,
                                       "essais": essais, "secondes": round(time.perf_counter() - debut, 2)}))


def _jouer_un_essai(env, monde, tache, i, pilote, T):
    """Dans le processus fils : la version de l'essai i, la trajectoire tirée, le texte rendu."""
    from pilote import code_renforcer
    from pilote.code_boucle import episode
    from reflexion.environnement import branche
    b = branche(env, i)
    journal_lp: list[float] = []
    choisir = choix_note(code_renforcer.tireur(code_renforcer.graine(tache["id"], "tirage", i), T), journal_lp) if T else None
    bilan = episode(b, pilote, pas_max=_ETAT.get("pas_max"), temps_max=_ETAT.get("temps_max", 600.0), choisir=choisir, mesurer_jetons=False)
    code_renforcer._CIBLES_TIREES.clear()
    rendu = b.m.render_source(monde.attache, b.v_code)
    return resume_d_une_trajectoire(bilan), rendu, journal_lp


def _essai_vide(avant: str, impasse, exception, secondes: float) -> tuple:
    return ({"actions": [], "retours": [], "sortes": [], "profondeurs": [], "pas": 0, "verdict rendu": None, "hors du masque": 0, "refusées": 0,
             "impasse": impasse, "exception": exception, "secondes": secondes, "profondeur max": 0}, avant, [])


def essai_isole(env, monde, tache, i, pilote, T, avant: str) -> tuple:
    """Un essai joué dans un processus fils (fork : il hérite du monde, de l'environnement et du réseau ; sa version meurt avec lui) et tué
    au-delà de `temps_max` + 30 s : un pas de l'environnement peut ne jamais rendre la main (vu le 2 novembre à 19 h : des fichiers à 20 – 57 min
    malgré `pas_max` 200 et `temps_max` 60, la borne de temps n'étant lue qu'entre deux pas). Un essai tué rend le fichier d'avant, `impasse` =
    « tué au temps ». Rend (résumé de la trajectoire, rendu, log-probabilités)."""
    # `os.fork` et non `multiprocessing` : l'ouvrier de `executer_avec_delai` est un processus « démon », qui n'a pas le droit d'en lancer
    import select
    import signal
    lecture, ecriture = os.pipe()
    pid = os.fork()
    if pid == 0:                                          # le fils
        os.close(lecture)
        try:
            try:
                r = _jouer_un_essai(env, monde, tache, i, pilote, T)
            except Exception as e:  # noqa: BLE001 — l'essai échoue, le fichier continue
                r = _essai_vide(avant, None, f"{type(e).__name__}: {str(e)[:200]}", 0.0)
            donnees = zlib.compress(pickle.dumps(r))
            with os.fdopen(ecriture, "wb") as f:
                f.write(donnees)
        finally:
            os._exit(0)
    os.close(ecriture)
    limite = _ETAT.get("temps_max", 600.0) + 30.0
    fin = time.monotonic() + limite
    morceaux, r = [], None
    with os.fdopen(lecture, "rb") as f:
        while True:
            reste = fin - time.monotonic()
            if reste <= 0 or not select.select([f], [], [], reste)[0]:
                break
            m = os.read(f.fileno(), 1 << 20)
            if not m:
                try:
                    r = pickle.loads(zlib.decompress(b"".join(morceaux)))
                except Exception:  # noqa: BLE001 — un fils mort en route
                    r = None
                break
            morceaux.append(m)
    try:
        os.kill(pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    os.waitpid(pid, 0)
    return r if r is not None else _essai_vide(avant, "tué au temps", None, limite)


def choix_note(choisir, journal: list[float]):
    """Le choix tiré (`code_renforcer.tireur`) qui note, pour chaque décision, le log de la probabilité NON tempérée de la clé tirée (la somme
    des candidats de même clé, `_CIBLES_TIREES`) : la vraisemblance de la trajectoire selon le réseau, un trait du critique (pas 3)."""
    import numpy as np
    from pilote import code_renforcer

    def choisir_et_noter(scores) -> int:
        i = choisir(scores)
        x = np.asarray(scores, dtype=np.float64)
        p = np.exp(x - x.max())
        p /= p.sum()
        cibles = code_renforcer._CIBLES_TIREES[-1] if code_renforcer._CIBLES_TIREES else [i]
        journal.append(float(np.log(max(p[cibles].sum(), 1e-30))))
        return i
    return choisir_et_noter


def garde(bilan: dict, k: int) -> int:
    """L'essai gardé à K = k : le premier i < k dont le filtre est vert, sinon 0 (le comportement sans réessai)."""
    for e in bilan["essais"][:k]:
        if e["filtre"]["ok"]:
            return e["i"]
    return 0


def resumer_fichiers(bilans: list[dict], k_mesures=K_MESURES) -> dict:
    """Par côté et par K : fichiers à arbre identique (le juge), filtre vert, coïncidences (filtre vert, arbre différent), plafond d'un
    filtre parfait (un essai identique parmi les K), essais joués jusqu'au premier vert, pytest lancés, secondes."""
    sortie = {}
    for split in sorted({b["split"] for b in bilans}) + ["tout"]:
        bs = [b for b in bilans if split == "tout" or b["split"] == split]
        d = {"fichiers": len(bs), "avec pytest": sum(b["avec pytest"] for b in bs),
             "filtre aveugle (le fichier d'avant passe)": sum(bool(b["filtre aveugle"] and b["filtre aveugle"]["ok"]) for b in bs),
             "pytest lancés (filtre, tous les essais)": sum(e["filtre"].get("pytest") and not e["filtre"].get("en cache") for b in bs for e in b["essais"])
             + sum(bool(b["filtre aveugle"] and b["filtre aveugle"].get("pytest")) for b in bs),
             "secondes par fichier": _quantiles([b["secondes"] for b in bs]),
             "secondes de jeu par essai": _quantiles([e["secondes jeu"] for b in bs for e in b["essais"]]),
             "secondes de filtre par essai": _quantiles([e["secondes filtre"] for b in bs for e in b["essais"]]),
             "pas par essai": _quantiles([e["pas"] for b in bs for e in b["essais"]]), "par K": {}}
        for k in k_mesures:
            gardes = [(b, b["essais"][garde(b, k)]) for b in bs if b["essais"]]
            verts = [(b, e) for b, e in gardes if e["filtre"]["ok"]]
            d["par K"][k] = {
                "arbre identique": sum(e["juge"]["ast identique"] for _, e in gardes),
                "arbre identique non trivial": sum(e["juge"]["ast identique"] and not e["juge"]["trivial"] for _, e in gardes),
                "filtre vert": len(verts),
                "coïncidences (filtre vert, arbre différent)": sum(not e["juge"]["ast identique"] for _, e in verts),
                "coïncidences hors filtre aveugle": sum(not e["juge"]["ast identique"] and not (b["filtre aveugle"] or {}).get("ok") for b, e in verts),
                "plafond filtre parfait (un essai identique parmi K)": sum(any(e["juge"]["ast identique"] for e in b["essais"][:k]) for b in bs),
                "plafond filtre parfait non trivial": sum(any(e["juge"]["ast identique"] and not e["juge"]["trivial"] for e in b["essais"][:k])
                                                          for b in bs),
                "faible (diffère et compile)": sum(e["juge"]["faible"] for _, e in gardes),
                "bonne fonction": sum(e["bonne fonction"] for _, e in gardes),
                "essais joués (arrêt au premier vert) : total": sum(min(k, garde(b, k) + 1) if b["essais"][garde(b, k)]["filtre"]["ok"] else k for b in bs if b["essais"]),
                "ne compile pas": sum(not e["juge"]["compile"] for _, e in gardes)}
        sortie[split] = d
    return sortie


def juger_commits(bilans: list[dict], k_mesures=K_MESURES, processus: int = 4) -> dict:
    """Pour Cortex : par K, le juge du commit — pytest avec tous les fichiers gardés posés ensemble (sans texte d'après), et tous les arbres
    identiques ; les pytest sont partagés entre K quand les textes gardés sont les mêmes."""
    commits = code_commits.commits_de_cortex()
    partage = code_commits.partage_de_cortex()
    par_commit: dict[str, dict[str, dict]] = {}
    for b in bilans:
        if b.get("source") == "cortex" and b["essais"]:
            par_commit.setdefault(b["sha"], {})[b["chemin"]] = b
    demandes: dict[str, tuple[str, dict[str, str]]] = {}
    plan: dict[tuple[str, int], str | None] = {}
    for sha, fichiers in par_commit.items():
        attendus = sorted(f["chemin"] for f in commits[sha]["fichiers_py"] if f["statut"] == "M")
        complet = set(fichiers) == set(attendus)
        for k in k_mesures:
            textes = {c: fichiers[c]["essais"][garde(fichiers[c], k)]["rendu"] for c in sorted(fichiers)}
            cle = sha[:7] + ":" + empreinte("\0".join(f"{c}\1{t}" for c, t in textes.items()))
            if complet and commits[sha].get("tests"):
                demandes[cle] = (sha, textes)
                plan[(sha, k)] = cle
            else:
                plan[(sha, k)] = None
    verdicts: dict[str, dict] = {}
    if demandes:
        with multiprocessing.get_context("fork").Pool(processus) as pool:
            for cle, r in zip(demandes, pool.imap(_pytest_d_une_demande, list(demandes.values()), chunksize=1)):
                verdicts[cle] = r
    sortie = {"pytest lancés (juge)": len(demandes)}
    for split in ("dev", "test", "tout"):
        shas = [s for s in par_commit if split == "tout" or partage.get(s) == split]
        d = {"commits": len(shas), "avec tests": sum(bool(commits[s].get("tests")) for s in shas), "par K": {}}
        for k in k_mesures:
            identiques, verts, deux, details = 0, 0, 0, []
            for sha in shas:
                fichiers = par_commit[sha]
                tous = all(fichiers[c]["essais"][garde(fichiers[c], k)]["juge"]["ast identique"] for c in fichiers)
                identiques += tous
                cle = plan[(sha, k)]
                v = verdicts.get(cle) if cle else None
                if v and v["ok"]:
                    verts += 1
                    deux += tous
                    details.append((sha[:7], v["détail"], tous))
            d["par K"][k] = {"arbre identique (commit)": identiques, "pytest verts": verts, "pytest vert ET arbre identique": deux,
                             "verts (sha, détail, arbre identique)": details}
        sortie[split] = d
    return sortie


def garde_log_proba(bilan: dict, k: int) -> dict:
    """La règle sans apprentissage : parmi les k premiers essais dont le filtre est vert, celui dont la trajectoire a la plus forte
    log-probabilité (somme des décisions tirées) ; aucun vert → l'essai 0. Exemple (`cea8c10 setup.py`, « Increment version to 0.2.1 ») :
    verts 0 (−15,5), 1 (−29,7), 2 (−3,0, `'0.1'`), 4, 6 (−4,9, `'0.2.1'`), 7 (−4,4) → l'essai 2, faux."""
    verts = [e for e in bilan["essais"][:k] if e["filtre"]["ok"]]
    if not verts:
        return bilan["essais"][0]
    return max(verts, key=lambda e: sum(e.get("log-probas") or [0.0]))


def relire(chemin: Path, k_mesures=K_MESURES) -> dict:
    """La lecture d'une mesure (pas 4) : le résumé par fichier refait, puis, croisé avec la borne (`pilote.kessais-borne.json`), où le réessai
    GAGNE (un fichier non trivial dont l'essai 0 est faux et un autre des K a l'arbre d'après : la valeur était visible, le tirage ne la
    choisissait pas d'abord) et où il ne PEUT RIEN (fichiers non couverts : une valeur neuve hors des origines pointables), avec la liste des
    fichiers justes (id, message, essais justes, rang de l'essai juste par la log-probabilité)."""
    with open(chemin, "rb") as f:
        bilans = pickle.load(f)
    borne_json = json.loads((MESURES / "pilote.kessais-borne.json").read_text(encoding="utf-8"))
    couverts = {}
    for cle in ("cortex", "commitpackft ≤ 40 opérations", "commitpackft simples"):
        for x in borne_json[cle]["fichiers"]:
            couverts.setdefault(x["id"], x)
    sortie: dict = {"mesure": Path(chemin).name, "fichiers": resumer_fichiers(bilans, k_mesures)}
    non_triviaux = [b for b in bilans if b["essais"] and not b["essais"][0]["juge"]["trivial"]]
    for k in k_mesures:
        justes = [b for b in non_triviaux if any(e["juge"]["ast identique"] for e in b["essais"][:k])]
        sortie[f"K = {k}"] = {
            "fichiers non triviaux": len(non_triviaux),
            "un essai juste parmi K (filtre parfait)": len(justes),
            "dont l'essai 0 est faux (gagné par le réessai avec un filtre parfait)": sum(not b["essais"][0]["juge"]["ast identique"] for b in justes),
            "gardé juste avec le filtre de la mesure": sum(b["essais"][garde(b, k)]["juge"]["ast identique"] for b in non_triviaux),
            "gardé juste, filtre puis la plus forte log-probabilité": sum(garde_log_proba(b, k)["juge"]["ast identique"] for b in non_triviaux),
            "justes parmi les fichiers couverts par la borne": sum(bool(couverts.get(b["id"], {}).get("couvert")) for b in justes),
            "justes hors borne (la borne se trompe)": [b["id"] for b in justes if b["id"] in couverts and not couverts[b["id"]]["couvert"]]}
    sortie["fichiers non triviaux couverts par la borne"] = sum(bool(couverts.get(b["id"], {}).get("couvert")) for b in non_triviaux)
    sortie["fichiers non triviaux non couverts (le réessai ne peut rien)"] = sum(b["id"] in couverts and not couverts[b["id"]]["couvert"]
                                                                                 for b in non_triviaux)
    liste = []
    for b in non_triviaux:
        bons = [e["i"] for e in b["essais"] if e["juge"]["ast identique"]]
        if bons:
            lp = [sum(e.get("log-probas") or [0.0]) for e in b["essais"]]
            rang = sorted(range(len(lp)), key=lambda i: -lp[i]).index(bons[0]) if lp else None
            liste.append({"id": b["id"], "split": b["split"], "message": b["message"][:100], "essais justes": bons, "sur": len(b["essais"]),
                          "rang du premier juste par la log-probabilité": rang,
                          "textes distincts parmi les K": len({empreinte(e["rendu"]) for e in b["essais"]})})
    sortie["fichiers justes"] = liste
    return sortie


def _pytest_d_une_demande(demande: tuple[str, dict[str, str]]) -> dict:
    sha, textes = demande
    commit = code_commits.commits_de_cortex()[sha]
    return pytest_en_cache(commit, textes)


def _quantiles(v: list[float]) -> dict:
    from pilote.code_boucle import quantiles
    return quantiles([float(x) for x in v])


def taches_de_la_source(source: str, splits: set[str], ops_max: int | None, limite: int | None, simples: bool) -> list[dict]:
    """Les tâches : Cortex (tous les fichiers `M`), ou CommitPackFT — les commits simples (`commits_simples_de_commitpackft`) par défaut."""
    if source == "cortex" or not simples:
        return code_commits.taches(source, splits, ops_max, limite)
    paquets = commits_simples_de_commitpackft(splits, ops_max)
    if limite and len(paquets) > limite:
        paquets = paquets[:: max(1, len(paquets) // limite)][:limite]
    return [{"id": f"commit:{p['sha'][:7]}:{p['chemin']}", "famille": "commit", "split": p["split"], "paquet": p, "erreur": None, "N": 0,
             "fichier": p["chemin"], "source": source} for p in paquets]


def preparer_le_pilote(modele: Path):
    from pilote.code_boucle import charger_reseau
    from pilote.code_commits_boucle import PiloteCommits
    from pilote.code_commits_demonstrations import TOKENISEUR
    from pilote.code_etat import Jetons, Vocabulaire
    from pilote.jetons import charger
    reseau = charger_reseau(modele)
    dossier = Path(reseau.demonstrations) if reseau.demonstrations and (Path(reseau.demonstrations) / "alphabet.json").exists() else code_commits.DOSSIER
    vocabulaire = Vocabulaire.lire(dossier / "vocabulaire.json")
    alphabet = {int(k): v for k, v in json.loads((dossier / "alphabet.json").read_text(encoding="utf-8")).items()}
    tok = charger(TOKENISEUR)
    return reseau, PiloteCommits(reseau, vocabulaire, Jetons(tok), alphabet, tok)


def main() -> None:
    parser = argparse.ArgumentParser(description="le réessai filtré par les tests sur les vrais commits : borne, K essais, juge")
    parser.add_argument("--borne", action="store_true", help="la borne (pas 1) sur Cortex et les commits simples de CommitPackFT test")
    parser.add_argument("--modele", type=Path, default=None)
    parser.add_argument("--source", choices=("cortex", "commitpackft"), default="cortex")
    parser.add_argument("--splits", default="dev,test")
    parser.add_argument("--tous", action="store_true", help="CommitPackFT : tous les fichiers (≤ --ops-max), pas seulement les commits simples")
    parser.add_argument("--k", type=int, default=8)
    parser.add_argument("--temperature", type=float, default=0.7)
    parser.add_argument("--processus", type=int, default=6)
    parser.add_argument("--limite", type=int, default=None)
    parser.add_argument("--ops-max", type=int, default=None)
    parser.add_argument("--delai", type=float, default=2400.0)
    parser.add_argument("--pas-max", type=int, default=None)
    parser.add_argument("--temps-max", type=float, default=600.0)
    parser.add_argument("--sortie", type=Path, default=None)
    parser.add_argument("--relire", type=Path, default=None, help="refaire le résumé d'une mesure depuis ses trajectoires (.trajectoires.pkl)")
    arguments = parser.parse_args()
    debut = time.perf_counter()
    MESURES.mkdir(parents=True, exist_ok=True)
    if arguments.relire:
        lecture = relire(arguments.relire)
        nom = arguments.sortie or Path(str(arguments.relire).removesuffix(".trajectoires.pkl") + ".lecture.json")
        Path(nom).write_text(json.dumps(lecture, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        print(json.dumps({k: v for k, v in lecture.items() if k.startswith("K =")}, ensure_ascii=False, indent=1, default=str))
        return
    if arguments.borne:
        resume = {"cortex": borne("cortex", {"dev", "test"}), "commitpackft simples": borne("commitpackft", {"dev", "test"}),
                  "commitpackft ≤ 40 opérations": borne("commitpackft", {"dev", "test"},
                                                        code_commits.paquets_de_commitpackft({"dev", "test"}, 40))}
        nom = arguments.sortie or MESURES / "pilote.kessais-borne.json"
        Path(nom).write_text(json.dumps(resume, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        for source, r in resume.items():
            print(source, json.dumps({s: {k: v for k, v in r[s].items()} for s in ("dev", "test", "tout") if s in r}, ensure_ascii=False, default=str)[:3000])
        print(f"{time.perf_counter() - debut:.0f} s")
        return
    splits = set(arguments.splits.split(","))
    _ETAT["tk"] = code_commits.module_takalaya()
    liste = taches_de_la_source(arguments.source, splits, arguments.ops_max, arguments.limite, not arguments.tous)
    reseau, _ETAT["pilote"] = preparer_le_pilote(arguments.modele)
    _ETAT.update(k=arguments.k, température=arguments.temperature, pas_max=arguments.pas_max, temps_max=arguments.temps_max,
                 commits=code_commits.commits_de_cortex() if arguments.source == "cortex" else {})
    if arguments.source == "cortex":
        apres: dict[str, dict[str, str]] = {}
        for p in code_commits.paquets_de_cortex(splits):
            apres.setdefault(p["sha"], {})[p["chemin"]] = p["apres"]
        _ETAT["apres"] = apres
    print(f"{len(liste)} fichiers ({arguments.source}, {arguments.splits}) ; K = {arguments.k}, T = {arguments.temperature} ; "
          f"préparation {time.perf_counter() - debut:.0f} s", flush=True)
    from pilote.code_boucle import executer_avec_delai
    bilans, exclues, tuees = [], [], []
    for k, (tache, brut) in enumerate(executer_avec_delai(liste, arguments.processus, arguments.delai, jouer)):
        if brut is None:
            tuees.append(tache["id"])
            continue
        b = pickle.loads(zlib.decompress(brut))
        if b.get("exclue"):
            exclues.append((b["id"], b["exclue"]))
            continue
        bilans.append(b)
        if (k + 1) % 20 == 0:
            n8 = sum(any(e["juge"]["ast identique"] for e in x["essais"]) for x in bilans)
            print(f"  {k + 1}/{len(liste)} · {time.perf_counter() - debut:.0f} s · un essai identique : {n8} · gardé identique (K={arguments.k}) : "
                  f"{sum(x['essais'][garde(x, arguments.k)]['juge']['ast identique'] for x in bilans)}", flush=True)
    resume = {"modèle": str(arguments.modele), "paramètres": sum(p.numel() for p in reseau.parameters()), "source": arguments.source,
              "k": arguments.k, "température": arguments.temperature, "secondes": round(time.perf_counter() - debut), "exclues": exclues,
              "tuées au délai": tuees, "fichiers": resumer_fichiers(bilans)}
    if arguments.source == "cortex":
        resume["commits"] = juger_commits(bilans, processus=min(arguments.processus, 4))
    resume["secondes"] = round(time.perf_counter() - debut)
    nom = arguments.sortie or MESURES / (f"pilote.kessais-{arguments.modele.stem.removeprefix('pilote-')}.{arguments.source}"
                                         f"{'' if arguments.source == 'cortex' or arguments.tous else '-simples'}.k{arguments.k}-t{arguments.temperature:g}."
                                         f"{arguments.splits.replace(',', '-')}")
    Path(f"{nom}.json").write_text(json.dumps(resume, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    with open(f"{nom}.trajectoires.pkl", "wb") as f:
        pickle.dump(bilans, f)
    print(json.dumps({k: v for k, v in resume.items() if k not in ("exclues",)}, ensure_ascii=False, indent=1, default=str)[:9000])


if __name__ == "__main__":
    main()
