"""Les démonstrations du pilote sur le code (PLAN-REFLEXION §11) : les solveurs écrits à la main (`reflexion/solveurs.py`) rejoués dans
l'environnement gelé, chaque pas lu en choix du `Constructeur` (`pilote/code_etat.py`).

Lancement : `cd poc && ../.venv/bin/python -m pilote.code_demonstrations --processus 12` (≈ 10 min, processeur seul).

À quoi ça sert : le jeu `data/jeux/reflexion/` garde, pour chaque pas, la fenêtre en texte et l'action en texte ; le pilote a besoin de
plus — l'état en éléments (`Etat`) et, pour chaque décision de l'action, la liste des candidats permis et ceux que le solveur a pris. Le
seul moyen d'avoir exactement ce que le pilote verra en boucle fermée est de rejouer le solveur dans le même environnement (le gel du
commit du jeu, `code_gel.py`) en appelant les mêmes fonctions que la boucle (`Etat`, `Constructeur`) : c'est ce que fait ce module. La
trajectoire rejouée est comparée à celle du jeu, action et retour, pas par pas.

**Les pas exclus de l'imitation** (comptés) :
- l'erreur injectée elle-même : le mot-clé `stirct`, l'occurrence `n_rx`, l'enveloppe `…_enveloppe_`, et, pour un appelant oublié, les
  pas de la racine qui passent à autre chose pendant que le site oublié est encore à faire. Les pas d'après (lire l'échec, rembobiner,
  refaire, ouvrir la sous-tâche manquante) restent : ils apprennent la correction ;
- les pas hors de la grammaire du pilote (une clé qu'aucun candidat ne porte : un nœud que la fenêtre ne montre pas, un rang qui n'est
  pas le suivant…).

**La sortie** : `data/jeux/pilote/code/<split>.pkl` — une liste de pas ; chacun : `lignes` (les éléments, int32, `LARGEUR_LIGNE`
colonnes), `hors` (les lignes des nœuds candidats qui ne sont pas des éléments), `sortes` (les symboles des sortes permises), `sorte`
(l'indice de celle du solveur), `decisions` (pour chacune : sa sorte, son symbole de contexte, ses candidats (élément, symbole, rang, hors)
et les indices des cibles), et `tâche`, `famille`, `split`, `N`, `erreur`, `pas`, `exclu`.
"""

from __future__ import annotations

import argparse
import gzip
import json
import multiprocessing
import pickle
import time
import zlib
from collections import Counter
from pathlib import Path

import numpy as np

from pilote import code_gel

DOSSIER = code_gel.DOSSIER
TOKENISEUR = code_gel.RACINE_POC / "data" / "modeles" / "pilote-code.tokeniseur.json"
JEU_V1 = code_gel.RACINE_POC / "data" / "jeux" / "reflexion"
SHA_INSTANTANE = "ae2d2a56aee00df2130924a02166dc6d6bcde662"

_ETAT: dict = {}


# ═══════════════════════════════ le vocabulaire, une fois ═══════════════════════════════

def valeurs_du_jeu(jeu: Path = JEU_V1) -> tuple[Counter, dict]:
    """Les valeurs écrites par les solveurs dans le train (tâches sans erreur injectée, hors commits), par clé : `nom=args` (enveloppe),
    `sorte=bool`, `contexte=lecture`… ; et les attributs de chaque type de calque créé (`créer_calque … asynchrone=False`)."""
    from code_python.convention import lire_op, valeur_en_texte
    comptes, attributs_de_calque = Counter(), {}
    with gzip.open(jeu / "train.jsonl.gz", "rt", encoding="utf-8") as f:
        for ligne in f:
            t = json.loads(ligne)
            if t.get("erreur") is not None or t["famille"] == "commit":
                continue
            for p in t["pas"]:
                a = p["action"]
                mots = a.split()
                if a.startswith("<op> copier"):           # jeu v2 : les attributs changés par une copie
                    from reflexion.environnement import lire_copie
                    for k, v in lire_copie(a)["attributs"].items():
                        comptes[(k, valeur_en_texte(v))] += 1
                elif a.startswith("<op>"):
                    o = lire_op(a)
                    if o["op"] in ("créer", "créer_calque"):
                        for k, v in o.get("attributs", {}).items():
                            comptes[(k, valeur_en_texte(v))] += 1
                        if o["op"] == "créer_calque":
                            comptes[("nom", valeur_en_texte(o["nom"]))] += 1
                            for k in o.get("attributs", {}):
                                attributs_de_calque.setdefault(o["type"], [])
                                if k not in attributs_de_calque[o["type"]]:
                                    attributs_de_calque[o["type"]].append(k)
                    elif o["op"] == "renommer":
                        comptes[("nom_neuf", valeur_en_texte(o["nom"]))] += 1
                elif mots[0] == "chercher":
                    comptes[("nom_cherché", mots[1])] += 1
                elif mots[0] == "ouvrir_sous_tâche":
                    for mot in mots[3:]:
                        k, _, v = mot.partition("=")
                        comptes[(k, v)] += 1
                elif mots[0] == "noter":                  # jeu v3 (P4) : les paires clé=valeur des notes (PLAN-FUSION F3)
                    for mot in mots[3:]:
                        k, _, v = mot.partition("=")
                        comptes[(k, v)] += 1
    return comptes, attributs_de_calque


def vocabulaire_du_jeu(env, jeu: Path = JEU_V1, seuil: int = 2, graphe: bool = False, erreurs: bool = False):
    """Le vocabulaire gelé du pilote : les symboles que l'environnement connaît (`amorcer`), toutes les clés de valeur, et les valeurs
    du train vues au moins `seuil` fois (les constantes) ; avec `graphe`, les symboles des arêtes du calque de travail (`code_graphe`) ;
    avec `erreurs` (F3), ceux des faits de P4 et de l'action `noter` (`code_graphe_erreurs`)."""
    from pilote.code_etat import Vocabulaire, amorcer
    from reflexion.environnement import ROLES
    v = Vocabulaire()
    amorcer(v, env)
    if graphe:
        from pilote.code_graphe import amorcer_graphe
        amorcer_graphe(v, env)
    if erreurs:
        from pilote.code_graphe_erreurs import amorcer_erreurs
        amorcer_erreurs(v, env)
    comptes, attributs_de_calque = valeurs_du_jeu(jeu)
    v.attributs_de_calque = attributs_de_calque
    for cle in ["nom_neuf", "nom_cherché", *ROLES]:
        v.id(f"clé:{cle}")
    for t, cles in attributs_de_calque.items():
        for k in cles:
            v.id(f"attr:{k}")
    for (cle, valeur), n in sorted(comptes.items()):
        for _ in range(n):
            v.compter_constante(cle, valeur)
    v.geler(seuil)
    return v


def tokeniseur(dossier_instantane: Path):
    """Le BPE du pilote sur le code (4 000 entrées), appris une fois sur les sources de l'instantané."""
    from pilote.jetons import apprendre, charger
    if TOKENISEUR.exists():
        return charger(TOKENISEUR)
    textes = [p.read_text(encoding="utf-8", errors="replace") for p in sorted((dossier_instantane / "poc").rglob("*.py"))]
    return apprendre(textes, TOKENISEUR, taille=4000)


# ═══════════════════════════════ un pas lu ═══════════════════════════════

def en_tableaux(etat, sortes: list[str], sorte: str | None, decisions, vocabulaire) -> dict:
    """Un pas en tableaux : les lignes des éléments, celles des nœuds hors de l'état, les sortes permises, les décisions."""
    from pilote.code_etat import K
    hors: list[int] = []
    lignes_hors = []
    sortie = []
    for d, cibles in decisions:
        cands = []
        for c in d.candidats:
            h = -1
            ligne = c.hors(etat)
            if ligne is not None:
                h = len(hors)
                hors.append(c.noeud_hors)
                lignes_hors.append(ligne)
            cands.append((c.element, vocabulaire.id(c.symbole), c.rang, h))
        sortie.append((K[d.sorte], vocabulaire.id(d.contexte), np.array(cands, dtype=np.int32).reshape(-1, 4), list(cibles)))
    pas = {"lignes": np.array(etat.lignes(), dtype=np.int32),
           "hors": np.array(lignes_hors, dtype=np.int32).reshape(-1, len(etat.elements[0].ligne)),
           "sortes": [vocabulaire.id(f"sorte:{s}") for s in sortes],
           "sorte": sortes.index(sorte) if sorte in sortes else -1, "decisions": sortie}
    if hasattr(etat, "aretes_tableau"):                # le calque de travail (PLAN-FUSION F2, `code_graphe.EtatGraphe`) : ses arêtes
        pas["aretes"] = etat.aretes_tableau(vocabulaire.id)
        pas["éléments"] = len(etat.elements)
    if hasattr(etat, "indices_de_faits"):              # F3 : les lignes qui sont des faits de P4 (pour l'ablation `sans_aretes_de_faits`)
        pas["faits"] = etat.indices_de_faits
    return pas


def constructeur_de(env, etat, traits: frozenset, alphabet: dict | None = None, tok=None):
    """Le constructeur des actions pour ces traits : `ConstructeurTypee` (les valeurs typées, `code_typee.py`) avec le trait `typee` —
    avec la tête texte si l'alphabet et le tokeniseur sont donnés (les commits), sans texte libre sinon (les tâches fabriquées) ;
    `Constructeur` autrement."""
    if "erreurs" in traits:                            # F3 : `noter` et les sortes du jeu v3 (`code_graphe_erreurs`)
        from pilote.code_graphe_erreurs import ConstructeurErreurs
        return ConstructeurErreurs(env, etat, alphabet, tok)
    if "typee" in traits:
        from pilote.code_typee import ConstructeurTypee
        return ConstructeurTypee(env, etat, alphabet, tok)
    from pilote.code_etat import Constructeur
    return Constructeur(env, etat)


def erreur_injectee(env, tache: dict, action: str, etat_tache: dict) -> bool:
    """Ce pas est-il l'erreur que le solveur fait exprès (voir l'en-tête) ?"""
    erreur = tache.get("erreur")
    if erreur is None:
        return False
    but = tache["but"]
    if erreur == "faute_de_frappe":
        mots = action.replace("=", " ").split()
        nom = but.get("nom")
        if nom and (nom[:2] + nom[3] + nom[2] + nom[4:]) in mots:
            return True
        nouveau = but.get("nouveau")
        if nouveau and (nouveau + "x" in mots or nouveau + "_" in mots):
            return True
        return False
    if erreur == "appelant_oublié":
        if etat_tache.get("échec lu") or env.cadre.profondeur > 0:
            return False
        restants, _ = env.a_faire_restants(env.cadre)
        sites = {env.journal.partie(f, "site") for f in restants}
        oublie = tache.get("erreur_site")
        if oublie in sites and (action == "lancer_tests" or (action.startswith("ouvrir_sous_tâche") and f"#{oublie} " not in action + " ")):
            return True
    return False


class EnregistreurDuPilote:
    """L'enregistreur des solveurs (même interface que `reflexion.solveurs.Enregistreur` : `faire(action)`, `env`, `pas`) qui lit chaque
    pas en état et en choix du pilote avant de l'exécuter."""

    def __init__(self, env, tache: dict, vocabulaire, jetons, traits: frozenset = frozenset()):
        self.env, self.tache, self.v, self.j = env, tache, vocabulaire, jetons
        self.traits = traits
        self.pas: list[dict] = []
        self.actions: list[tuple[str, str]] = []
        self.etat_tache: dict = {}
        self.temoin = True

    def noter(self, sorte: str, cible: int | str | None, valeur: str) -> None:
        """Une note du plan du solveur (P4, `reflexion.solveurs.Enregistreur.noter`) : jouée comme une action `noter`."""
        rep = "-" if cible is None else (cible if isinstance(cible, str) else f"#{cible}")
        self.faire(f"noter {sorte} {rep} {valeur}")

    def faire(self, action: str) -> str:
        from pilote.code_etat import cles_de_l_action, suivre
        from pilote.code_graphe import etat_de
        env = self.env
        obs = env.observer()
        exclu = None
        try:
            etat = etat_de(env, obs, self.v, self.j, self.traits)
            c = constructeur_de(env, etat, self.traits)
            sortes = c.sortes_permises()
            sorte, cles = cles_de_l_action(env, action)
            decisions, raison = suivre(c, sorte, cles)
            if sorte not in sortes:
                exclu = f"sorte hors du masque : {sorte}"
            elif raison is not None:
                exclu = f"hors grammaire : {sorte} : {raison}"
            elif erreur_injectee(env, self.tache, action, self.etat_tache):
                exclu = "erreur injectée"
            pas = en_tableaux(etat, sortes, sorte, decisions if raison is None else [], self.v)
            pas["texte du pilote"] = c.texte() if raison is None else None
        except ValueError as e:
            pas = {"lignes": None}
            exclu = f"état illisible : {e}"
        retour = env.agir(action)
        if action == "lancer_tests" and not retour.startswith("ok") and env.cadre.profondeur == 0:
            self.etat_tache["échec lu"] = True
        pas.update({"tâche": self.tache["id"], "famille": self.tache["famille"], "split": self.tache.get("split"), "N": self.tache.get("N"),
                    "erreur": self.tache.get("erreur"), "pas": len(self.actions), "exclu": exclu, "action": action})
        self.pas.append(pas)
        self.actions.append((action, retour))
        return retour


# ═══════════════════════════════ l'ouvrier ═══════════════════════════════

def monde_de_la_tache(tache: dict):
    """Le monde, la tâche préparée et le lanceur de tests d'une tâche, comme `reflexion.jeu.jouer_sans_garde` du jeu qui l'a écrite : le
    monde de l'instantané (rechargé avant la tâche dans l'environnement du jeu v1) ; pour une faute ou un ordre (jeu v2), une base où
    le texte a la faute, et la tâche préparée par `recherche.py`."""
    from reflexion.controles import lanceur
    tk, monde, index = _ETAT["tk"], _ETAT["monde"], _ETAT["index"]
    if tache["famille"] in ("faute", "ordre", "réparation"):
        from reflexion import recherche as R
        from reflexion.controles import DELAI_DE_RECHERCHE
        from reflexion.monde import monde_modifie
        if tache["famille"] == "réparation":               # jeu v3 (P4) : le contrôle refait (pytest en cache), puis la base mutée
            from reflexion.taches import preparer_reparation
            from pilote.code_graphe_erreurs import controle_de_reparation
            if "contrôle" not in tache:
                tache = {**tache, "contrôle": controle_de_reparation(tache, _ETAT["dossier"], index)}
            if not tache["contrôle"]["cassés"]:
                raise ValueError("réparation : aucun test cassé par la mutation (cache de pytest)")
        monde = monde_modifie(tk, _ETAT["dossier"], _ETAT["sha"], tache["textes_modifiés"])
        if tache["famille"] == "réparation":
            tache = preparer_reparation(monde, tache)
        else:
            tache = (R.preparer_faute if tache["famille"] == "faute" else R.preparer_ordre)(monde, tache)
        tests = lanceur(_ETAT["dossier"], tache["cibles_pytest"], {**{c: index.textes[c] for c in tache["touchés"]}, **tache["textes_modifiés"]},
                        {c: index.textes[c] for c in tache["touchés"]}, delai=DELAI_DE_RECHERCHE)
        return monde, tache, tests
    if tache["famille"] == "commit":                  # le fichier d'avant du commit, ses opérations rejouées (`taches.tache_de_commit`)
        from reflexion.monde import DOSSIER as DOSSIER_REFLEXION
        from reflexion.taches import tache_de_commit
        r = tache_de_commit(tk, tache["paquet"])
        if r is None:
            raise ValueError("rejeu sans texte d'après")
        monde, tache = r
        return monde, tache, lanceur(DOSSIER_REFLEXION / "commits" / tache["sha"][:12], tache["cibles_pytest"], {})
    if hasattr(monde, "recharger"):
        monde.recharger(tk)
    return monde, tache, lanceur(_ETAT["dossier"], tache["cibles_pytest"], {c: index.textes[c] for c in tache["touchés"]})


def taches_de_commits() -> list[dict]:
    """Les tâches tirées des commits du jeu, comme `reflexion.jeu.main` les ajoute (les fichiers de test lents retirés). Les commits sont
    ceux dont le jeu a une trajectoire (`commit:<sha>:<chemin>`), lus dans `modifications_git.jsonl` (`paquets_git`) : le filtre de taille
    du jeu lisait `operations_git.jsonl`, réécrit à 06 h 45 par un autre chantier dans un autre format (il ne retrouve plus rien)."""
    from code_python.jeu_operations import JEUX, paquets_git
    from reflexion.monde import DOSSIER as DOSSIER_REFLEXION
    from reflexion.monde import instantane
    from reflexion.taches import partage
    lents = {c for c, d in (_ETAT["index"].durees or {}).items() if d > 15}
    voulus = set()
    for split in ("train", "dev", "test"):
        with gzip.open(_ETAT["jeu"] / f"{split}.jsonl.gz", "rt", encoding="utf-8") as f:
            for ligne in f:
                if '"famille": "commit"' in ligne:
                    voulus.add(json.loads(ligne)["id"])
    tests = {}
    for ligne in open(JEUX / "modifications_git.jsonl", encoding="utf-8"):
        c = json.loads(ligne)
        if c.get("tests"):
            tests[c["sha"]] = [x for test in c["tests"] for x in test["commande"].split("pytest -q ", 1)[1].split()]
    paquets = [{**p, "cibles_pytest": tests[p["sha"]]} for p in paquets_git(JEUX / "modifications_git.jsonl")
               if p["sha"] in tests and f"commit:{p['sha'][:7]}:{p['chemin']}" in voulus]
    sortie = []
    for p in paquets:
        instantane(p["sha"], DOSSIER_REFLEXION / "commits")
        p["cibles_pytest"] = [c for c in p["cibles_pytest"] if c.split("::")[0] not in lents]
        sortie.append({"id": f"commit:{p['sha'][:7]}:{p['chemin']}", "famille": "commit", "split": partage(p["chemin"]), "paquet": p,
                       "erreur": None, "N": 0, "fichier": p["chemin"]})
    return sortie


def issue(env, tache: dict) -> dict:
    """Ce que la trajectoire a fait du code, pour les familles de recherche du jeu v2 (`reflexion.jeu.issue_de`) ; rien sinon."""
    from reflexion import jeu
    return jeu.issue_de(env, tache) if hasattr(jeu, "issue_de") else {}


def jouer(tache: dict) -> bytes:
    """Une tâche jouée par son solveur dans le monde gelé, chaque pas lu par le pilote ; rend les pas (pickle compressé)."""
    from reflexion import solveurs
    from reflexion.environnement import Environnement
    try:
        monde, tache, tests = monde_de_la_tache(tache)
    except Exception as e:  # noqa: BLE001 — la préparation d'une tâche de recherche : la tâche est écartée, comptée
        return zlib.compress(pickle.dumps({"id": tache["id"], "split": tache["split"], "pas": [], "actions": [], "verdict": None,
                                           "exception": f"préparation : {type(e).__name__}: {str(e)[:200]}"}))
    env = Environnement(monde, tache, lanceur_de_tests=tests)
    rec = EnregistreurDuPilote(env, tache, _ETAT["vocabulaire"], _ETAT["jetons"], _ETAT.get("traits", frozenset()))
    erreur = None
    try:
        # le jeu v2 répartit les familles de recherche par `solveurs.solveur` (`recherche.SOLVEURS_DE_RECHERCHE`)
        (solveurs.solveur(tache["famille"]) if hasattr(solveurs, "solveur") else solveurs.SOLVEURS[tache["famille"]])(rec, tache)
    except Exception as e:  # noqa: BLE001 — compté
        erreur = f"{type(e).__name__}: {str(e)[:200]}"
    finally:
        verdict = env.verdict
        env.fermer()
    return zlib.compress(pickle.dumps({"id": tache["id"], "split": tache["split"], "pas": rec.pas, "actions": rec.actions,
                                       "verdict": verdict, "exception": erreur}))


JEU_V2 = code_gel.RACINE_POC / "data" / "jeux" / "reflexion-v2"
JEU_V3 = code_gel.RACINE_POC / "data" / "jeux" / "reflexion-v3"       # le jeu de P4 : notes, erreurs en faits, famille réparation


def variantes_d_ordre(index, taches: list[dict], par_tache: int) -> list[dict]:
    """Plus de démonstrations pour l'ordre des arguments (42 tâches au jeu v2, 27 au train) : la même fonction, la même paire de
    paramètres, mais deux AUTRES appels échangés. `recherche.candidats_ordre` tire les deux appels par `tirage(clé, …)` (sha256) ; la
    k-ième variante est la même fabrique avec `tirage` lu sur « clé:variante<k> » (remplacé le temps de l'appel, dans ce processus
    seulement : le fichier n'est pas touché). Seules les fonctions du train ; une variante qui échange les mêmes appels qu'une tâche déjà
    là est écartée. L'id est celui de la tâche suivi de « #v<k> »."""
    from reflexion import recherche as R
    vues = {(t["id"], tuple(t["inversés"])) for t in taches if t["famille"] == "ordre"}
    origine = R.tirage
    sortie = []
    try:
        for k in range(1, par_tache + 1):
            R.tirage = lambda cle, modulo, k=k: origine(f"{cle}:variante{k}", modulo)
            for t in R.candidats_ordre(index):
                if t["split"] != "train" or (t["id"], tuple(t["inversés"])) in vues:
                    continue
                vues.add((t["id"], tuple(t["inversés"])))
                sortie.append({**t, "id": f"{t['id']}#v{k}"})
    finally:
        R.tirage = origine
    return sorted(sortie, key=lambda t: t["id"])


def preparer(version: str = "v1", graphe: bool = False, erreurs: bool = False, splits=("train", "dev", "test")):
    """Le monde gelé de l'instantané, l'index, les tâches (celles du jeu), le tokeniseur, le vocabulaire ; rangés dans `_ETAT` (les
    ouvriers en héritent par fork). `version` : « v1 » (le jeu `data/jeux/reflexion/`, gel 9f51f22) ou « v2 » (le jeu des tâches de
    recherche, `data/jeux/reflexion-v2/`, gel au commit que son résumé donne, avec son propre module takalaya `reflexion/module.py`)."""
    from pilote.code_etat import Jetons
    if version in ("v2", "v3"):                       # v3 (F3) : le gel du jeu de P4 (HEAD c62cd72, notes et erreurs en faits), même module
        jeu_dir = JEU_V2 if version == "v2" else JEU_V3
        resume = json.loads((jeu_dir / "resume.json").read_text(encoding="utf-8"))
        sha_gel, sha = resume["code de l'analyseur"]["HEAD"], resume["instantané"]
        code_gel.installer(sha_gel)
        from reflexion.module import charger
        tk = code_gel.module_de_la_reflexion(charger)          # `CORTEX_TAKALAYA_REFLEXION` : le module D155–D159 à la place du gelé
    else:
        code_gel.installer()
        tk = code_gel.takalaya_gele()
        sha, jeu_dir = SHA_INSTANTANE, JEU_V1
    from reflexion import jeu
    from reflexion.controles import durees_des_tests
    from reflexion.environnement import Environnement
    from reflexion.monde import instantane, monde_du_poc
    from reflexion.taches import Index
    sha, dossier = instantane(sha)
    monde = monde_du_poc(tk, dossier, sha)
    if hasattr(monde, "figer"):
        monde.figer(DOSSIER / f"base-{sha[:7]}.rkyv")
    index = Index(monde)
    # les durées des fichiers de test (2 min 30 de pytest) : mesurées une fois, gardées à côté des démonstrations (les cibles pytest des
    # tâches viennent du jeu, ci-dessous ; les durées ne servent plus qu'à la sélection, qui ne doit pas varier avec la charge)
    garde_durees = (DOSSIER if version == "v1" else DOSSIER.with_name("code-v2")) / "durees_des_tests.json"
    if garde_durees.exists():
        index.durees = json.loads(garde_durees.read_text(encoding="utf-8"))
    else:
        index.durees = durees_des_tests(dossier, [c.removeprefix("poc/") for c in index.tests], processus=4)
        garde_durees.parent.mkdir(parents=True, exist_ok=True)
        garde_durees.write_text(json.dumps(index.durees, ensure_ascii=False, indent=0), encoding="utf-8")
    taches = jeu.selection(index)
    if hasattr(monde, "indexer_les_parents"):
        monde.indexer_les_parents()
    if version in ("v2", "v3"):
        jeu._ETAT.update(tk=tk, monde=monde, index=index, dossier=dossier, sha=sha, fautes=None)
        garde = DOSSIER.with_name("code-v2") / "taches_de_recherche.pkl"      # la fabrique des fautes : 26 min (pytest par candidate)
        if garde.exists():
            recherche = pickle.loads(garde.read_bytes())
        else:
            recherche = jeu.taches_de_recherche(index, 8, None)
            garde.parent.mkdir(parents=True, exist_ok=True)
            garde.write_bytes(pickle.dumps(recherche))
        taches += recherche
        if version == "v3":                           # les tâches de réparation du jeu v3, refaites depuis ses lignes (F3)
            from pilote.code_graphe_erreurs import taches_de_reparation_du_jeu
            reparations, bilan = taches_de_reparation_du_jeu(monde, index, jeu_dir, splits)
            _ETAT["réparations refaites"] = bilan
            print(f"réparations du jeu v3 : {bilan}", flush=True)
            taches += reparations
    # les cibles pytest d'une tâche dépendent des durées des fichiers de test mesurées à la préparation (seuil de 15 s), qui varient avec
    # la charge de la machine : on reprend celles du jeu, tâche par tâche (sinon autres tests, autres retours, cache de pytest manqué)
    du_jeu = {}
    for split in ("train", "dev", "test"):
        with gzip.open(jeu_dir / f"{split}.jsonl.gz", "rt", encoding="utf-8") as f:
            for ligne in f:
                t = json.loads(ligne)
                du_jeu[t["id"]] = t.get("cibles_pytest")
    for t in taches:
        if du_jeu.get(t["id"]) is not None:
            t["cibles_pytest"] = du_jeu[t["id"]]
    _ETAT["cibles du jeu"] = sum(t["id"] in du_jeu for t in taches)
    env = Environnement(monde, taches[0])
    vocabulaire = vocabulaire_du_jeu(env, jeu_dir, graphe=graphe, erreurs=erreurs)
    env.fermer()
    if hasattr(monde, "recharger"):
        monde.recharger(tk)
    _ETAT.update(tk=tk, monde=monde, index=index, dossier=dossier, vocabulaire=vocabulaire, jetons=Jetons(tokeniseur(dossier)), sha=sha,
                 version=version, jeu=jeu_dir)
    return taches


def main() -> None:
    parser = argparse.ArgumentParser(description="les démonstrations du pilote sur le code (PLAN-REFLEXION §11)")
    parser.add_argument("--processus", type=int, default=12)
    parser.add_argument("--limite", type=int, default=None)
    parser.add_argument("--sortie", type=Path, default=None, help="data/jeux/pilote/code (v1) ou data/jeux/pilote/code-v2 (v2)")
    parser.add_argument("--jeu", choices=("v1", "v2", "v3"), default="v1")
    parser.add_argument("--splits", default="train,dev,test", help="côtés joués (F3 : train,dev suffisent à l'imitation)")
    parser.add_argument("--familles", default=None, help="familles jouées, séparées par des virgules (toutes par défaut)")
    parser.add_argument("--traits", default="", help="traits de l'état ajoutés (`code_etat.TRAITS`), séparés par des virgules")
    parser.add_argument("--variantes-ordre", type=int, default=0,
                        help="pour chaque tâche d'ordre du train, jusqu'à N variantes (deux autres appels échangés : `variantes_d_ordre`)")
    arguments = parser.parse_args()
    arguments.sortie = arguments.sortie or (DOSSIER if arguments.jeu == "v1" else DOSSIER.with_name("code-v2"))
    debut = time.perf_counter()
    traits = frozenset(x for x in arguments.traits.split(",") if x)
    splits = tuple(arguments.splits.split(","))
    taches = preparer(arguments.jeu, graphe="graphe" in traits, erreurs="erreurs" in traits, splits=splits)
    taches = [t for t in taches if t["split"] in splits]
    if arguments.familles:
        taches = [t for t in taches if t["famille"] in set(arguments.familles.split(","))]
    _ETAT["traits"] = traits
    if arguments.variantes_ordre:
        variantes = variantes_d_ordre(_ETAT["index"], taches, arguments.variantes_ordre)
        print(f"{len(variantes)} variantes d'ordre (train)", flush=True)
        taches += variantes
    if arguments.limite:
        taches = taches[:: max(1, len(taches) // arguments.limite)][:arguments.limite]
    print(f"{len(taches)} tâches ; préparation {time.perf_counter() - debut:.0f} s", flush=True)
    arguments.sortie.mkdir(parents=True, exist_ok=True)
    _ETAT["vocabulaire"].ecrire(arguments.sortie / "vocabulaire.json")
    reference = {}
    for split in ("train", "dev", "test"):
        with gzip.open(_ETAT["jeu"] / f"{split}.jsonl.gz", "rt", encoding="utf-8") as f:
            for ligne in f:
                t = json.loads(ligne)
                reference[t["id"]] = [(p["action"], p["retour"]) for p in t["pas"]]
    par_split = {"train": [], "dev": [], "test": []}
    bilan = Counter()
    raisons = Counter()
    differences = []
    with multiprocessing.get_context("fork").Pool(arguments.processus) as pool:
        for k, brut in enumerate(pool.imap(jouer, taches, chunksize=1)):
            t = pickle.loads(zlib.decompress(brut))
            ref = reference.get(t["id"])
            bilan["tâches"] += 1
            if t["exception"]:
                bilan["exceptions"] += 1
                differences.append((t["id"], t["exception"]))
            if ref is not None and ref != t["actions"]:
                bilan["trajectoires différentes du jeu"] += 1
                premier = next((i for i, (a, b) in enumerate(zip(ref, t["actions"])) if a != b), min(len(ref), len(t["actions"])))
                differences.append((t["id"], premier, ref[premier] if premier < len(ref) else None,
                                    t["actions"][premier] if premier < len(t["actions"]) else None))
            for p in t["pas"]:
                bilan["pas"] += 1
                if p["exclu"]:
                    bilan["pas exclus"] += 1
                    raisons[p["exclu"][:90]] += 1
                par_split[t["split"]].append(p)
            if (k + 1) % 100 == 0:
                print(f"  {k + 1}/{len(taches)} · {time.perf_counter() - debut:.0f} s", flush=True)
    for split, pas in par_split.items():
        with open(arguments.sortie / f"{split}.pkl", "wb") as f:
            pickle.dump(pas, f, protocol=pickle.HIGHEST_PROTOCOL)
    (arguments.sortie / "traits.json").write_text(json.dumps(sorted(_ETAT["traits"])), encoding="utf-8")
    resume = {"tâches": len(taches), "traits": sorted(_ETAT["traits"]), "variantes d'ordre": arguments.variantes_ordre, "bilan": dict(bilan), "pas par côté": {s: len(p) for s, p in par_split.items()},
              "exclus, raisons": dict(raisons.most_common(40)), "différences avec le jeu (20 premières)": differences[:20],
              "symboles": len(_ETAT["vocabulaire"].symboles), "secondes": round(time.perf_counter() - debut)}
    (arguments.sortie / "resume.json").write_text(json.dumps(resume, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(json.dumps(resume, ensure_ascii=False, indent=1, default=str)[:5000])


if __name__ == "__main__":
    main()
