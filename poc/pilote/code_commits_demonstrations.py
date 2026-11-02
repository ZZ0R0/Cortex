"""Les démonstrations du pilote sur les vrais commits (PLAN-REFLEXION §17) : le solveur guidé par le message (`code_commits.py`) rejoué
dans l'environnement de la réflexion, chaque pas lu en choix du constructeur à tête texte (`code_texte.py`) sur l'état avec la demande
(`code_demande.py`).

Lancement : `cd poc && ../.venv/bin/python -m pilote.code_commits_demonstrations --processus 20 --ops-max 40` (≈ 30 min, processeur).

À quoi ça sert : comme `code_demonstrations.py` pour les tâches fabriquées — le seul moyen d'avoir exactement ce que le pilote verra en
boucle fermée est de rejouer le solveur en appelant les mêmes fonctions que la boucle (`EtatDemande`, `ConstructeurTexte`). Les pas exclus
(comptés) : les sortes que le pilote n'écrit pas (`op:texte`, `op:attribut`, `op:renommer_calque`, `op:déplacer`), une valeur qu'aucun
morceau n'exprime (un caractère hors de l'alphabet), un nœud que la fenêtre ne montre pas.

**Le vocabulaire** (`vocabulaire.json`) : celui des démonstrations des tâches fabriquées (`data/jeux/pilote/code-v2-ordre/`, 1 320
symboles, pour que leurs pas restent lisibles par le même réseau) étendu de `clé:message`, `mot:texte`, `mot:résolu`, d'un symbole par
jeton de l'alphabet (`jeton:<id>`), et des constantes de CommitPackFT train (une valeur vue au moins `SEUIL_CONSTANTE` fois : `nom=self`,
`texte=None`…). **L'alphabet** (`alphabet.json`) : les jetons fréquents des valeurs neuves du train, plus chaque caractère.

Sortie : `data/jeux/pilote/commits/{train,dev,test}.pkl` (le format de `code_demonstrations.en_tableaux`), `vocabulaire.json`,
`traits.json`, `alphabet.json`, `resume.json`.
"""

from __future__ import annotations

import argparse
import json
import multiprocessing
import pickle
import time
import warnings
import zlib
from collections import Counter
from pathlib import Path

from pilote import code_commits
from pilote.code_commits import DOSSIER, RACINE_POC

VOCABULAIRE_DE_BASE = RACINE_POC / "data" / "jeux" / "pilote" / "code-v2-ordre" / "vocabulaire.json"
# la génération typée (PLAN-INTELLIGENCE P1, `code_typee.py`) : le vocabulaire des tâches fabriquées typées, s'il existe, sert de base
VOCABULAIRE_TYPE = RACINE_POC / "data" / "jeux" / "pilote" / "code-v2-typee" / "vocabulaire.json"
VOCABULAIRE_GRAPHE = RACINE_POC / "data" / "jeux" / "pilote" / "code-v2-graphe" / "vocabulaire.json"   # avec les symboles d'arête (PLAN-FUSION F2)
DOSSIER_GRAPHE = RACINE_POC / "data" / "jeux" / "pilote" / "commits-graphe"
TRAITS_GRAPHE = ("typee", "graphe")        # l'encodeur par propagation : aucun trait écrit à la main (`code_graphe.py`)
DOSSIER_TYPE = DOSSIER.with_name("commits-typee")
TOKENISEUR = RACINE_POC / "data" / "modeles" / "pilote-code.tokeniseur.json"
TRAITS = ("nom_du_but",)                   # les traits des démonstrations des tâches fabriquées (le même état pour les deux jeux)
TRAITS_TYPES = ("nom_du_but", "sous_tests", "valeur_actuelle", "typee")   # ceux de la génération typée (`code_etat.TRAITS`)
SEUIL_CONSTANTE = 20
CONSTANTES_MAX_PAR_CLE = 64
SORTES_NON_ECRITES = ("op:texte", "op:attribut", "op:renommer_calque", "op:déplacer")
_ETAT: dict = {}


# ═══════════════════════════════ le vocabulaire et l'alphabet ═══════════════════════════════

def valeurs_du_train(paquets_et_ops: list[tuple[dict, list[dict]]]) -> Counter:
    """(clé, valeur en texte d'action) → compte, sur les opérations de référence du train."""
    from code_python.convention import valeur_en_texte
    comptes: Counter = Counter()
    for _, ops in paquets_et_ops:
        for o in ops:
            if o["op"] in ("créer", "créer_calque"):
                for k, v in (o.get("attributs") or {}).items():
                    comptes[(k, valeur_en_texte(v))] += 1
                if o["op"] == "créer_calque":
                    comptes[("nom", valeur_en_texte(o["nom"]))] += 1
            elif o["op"] == "renommer":
                comptes[("nom_neuf", valeur_en_texte(o["nom"]))] += 1
    return comptes


def vocabulaire_etendu(base: Path | None, comptes: Counter, alphabet: dict[int, str], seuil: int = SEUIL_CONSTANTE, env=None):
    """Le vocabulaire des tâches fabriquées étendu (voir l'en-tête) ; les symboles de la base gardent leurs ids. Sans fichier de base
    (les tests), un vocabulaire neuf amorcé sur l'environnement (`code_etat.amorcer`)."""
    from pilote.code_etat import Vocabulaire, amorcer
    if base is not None and Path(base).exists():
        v = Vocabulaire.lire(base)
    else:
        v = Vocabulaire()
        amorcer(v, env)
        for cle in ("nom_neuf", "nom_cherché", "partie", "message"):
            v.id(f"clé:{cle}")
    v.gele = False
    from pilote.code_etat import MOTS, ORIGINES
    for s in ("clé:message", "mot:texte", "mot:résolu", "fin_texte", *(f"mot:{m}" for m in MOTS), *(f"origine:{o}" for o in ORIGINES)):
        v.id(s)
    for i in sorted(alphabet):
        v.id(f"jeton:{i}")
    par_cle: dict[str, list[tuple[int, str]]] = {}
    for (cle, valeur), n in comptes.items():
        if n >= seuil and " " not in valeur:
            par_cle.setdefault(cle, []).append((n, valeur))
    for cle, liste in par_cle.items():
        for n, valeur in sorted(liste, reverse=True)[:CONSTANTES_MAX_PAR_CLE]:
            if valeur not in v.constantes.setdefault(cle, []):
                v.constantes[cle].append(valeur)
                v.id(f"val:{cle}={valeur}")
    # la sous-tâche d'un calque que le commit crée au niveau du fichier : `partie=neuf` (`code_commits.solveur_commit_demande`) ; les
    # noms des calques sans nom (une compréhension, une lambda), toujours des constantes
    from code_python.convention import valeur_en_texte
    for cle, valeur in [("partie", "neuf")] + [("nom", valeur_en_texte(x)) for x in ("<listcomp>", "<genexpr>", "<lambda>", "<dictcomp>", "<setcomp>")]:
        if valeur not in v.constantes.setdefault(cle, []):
            v.constantes[cle].append(valeur)
            v.id(f"val:{cle}={valeur}")
    v.gele = True
    return v


def operations_de_reference(source: str, splits: set[str], ops_max: int | None, limite: int | None) -> list[tuple[dict, list[dict]]]:
    """(paquet, opérations de référence) des fichiers d'une source — les opérations du jeu `operations_<source>.jsonl` (sans rejeu)."""
    if source == "cortex":
        ops = {}
        for ligne in (code_commits.JEUX_CODE / "operations_git.jsonl").open(encoding="utf-8"):
            o = json.loads(ligne)
            ops[(o["sha"], o["chemin"])] = o["operations"]
        return [(p, ops.get((p["sha"], p["chemin"]), [])) for p in code_commits.paquets_de_cortex(splits)]
    partage = json.loads(code_commits.PARTAGE_COMMITPACKFT.read_text(encoding="utf-8"))
    voulus = {n for split in splits for n in partage[split]}
    sortie = []
    for ligne in (code_commits.JEUX_CODE / "operations_commitpackft.jsonl").open(encoding="utf-8"):
        o = json.loads(ligne)
        if o["numero"] in voulus and o.get("operations") and (ops_max is None or len(o["operations"]) <= ops_max):
            sortie.append(({"message": o["message"], "avant": "", "numero": o["numero"]}, o["operations"]))
    if limite and len(sortie) > limite:
        sortie = sortie[:: max(1, len(sortie) // limite)][:limite]
    return sortie


# ═══════════════════════════════ un pas lu ═══════════════════════════════

class EnregistreurCommits:
    """L'enregistreur des solveurs (interface `faire(action)`, `env`, `pas`) qui lit chaque pas en état (`EtatDemande`) et en choix
    (`ConstructeurTexte`, `suivre_texte`) avant de l'exécuter — `code_demonstrations.EnregistreurDuPilote` avec la demande et la tête texte."""

    def __init__(self, env, tache: dict, vocabulaire, jetons, alphabet: dict[int, str], tok, traits: frozenset = frozenset()):
        self.env, self.tache, self.v, self.j = env, tache, vocabulaire, jetons
        self.alphabet, self.tok, self.traits = alphabet, tok, traits
        self.pas: list[dict] = []
        self.actions: list[tuple[str, str]] = []

    def faire(self, action: str) -> str:
        from pilote.code_demonstrations import en_tableaux
        from pilote.code_graphe import etat_de
        from pilote.code_etat import cles_de_l_action, sorte_d_une_action
        from pilote.code_texte import ConstructeurTexte, suivre_texte
        env = self.env
        obs = env.observer()
        exclu = None
        texte_du_pilote = None
        voies = {}
        try:
            etat = etat_de(env, obs, self.v, self.j, self.traits, demande=True)
            typee = "typee" in self.traits
            if typee:
                from pilote.code_typee import ConstructeurTypee, suivre_typee
                c = ConstructeurTypee(env, etat, self.alphabet, self.tok)
            else:
                c = ConstructeurTexte(env, etat, self.alphabet, self.tok)
            sortes = c.sortes_permises()
            sorte = sorte_d_une_action(action)
            if sorte in SORTES_NON_ECRITES:
                exclu = f"sorte non écrite par le pilote : {sorte}"
                decisions = []
            else:
                sorte, cles = cles_de_l_action(env, action)
                if typee:
                    decisions, raison, voies = suivre_typee(c, sorte, cles)
                else:
                    decisions, raison = suivre_texte(c, sorte, cles)
                if sorte not in sortes:
                    exclu = f"sorte hors du masque : {sorte}"
                elif raison is not None:
                    exclu = f"hors grammaire : {sorte} : {raison}"
                    decisions = []
                else:
                    texte_du_pilote = c.texte()
                    if texte_du_pilote != action:
                        exclu = f"réécriture différente : {texte_du_pilote[:60]!r}"
            pas = en_tableaux(etat, sortes, sorte, decisions, self.v)
            pas["texte du pilote"] = texte_du_pilote
            pas["décisions de texte"] = sum(1 for d, _ in decisions if d.contexte in ("mot:texte", "mot:prose"))
            pas["voies"] = voies
        except ValueError as e:
            pas = {"lignes": None, "hors": None, "sortes": [], "sorte": -1, "decisions": []}
            exclu = f"état illisible : {e}"
        retour = env.agir(action)
        pas.update({"tâche": self.tache["id"], "famille": "commit", "split": self.tache.get("split"), "N": self.tache.get("N"),
                    "erreur": None, "pas": len(self.actions), "exclu": exclu, "action": action})
        self.pas.append(pas)
        self.actions.append((action, retour))
        return retour


def jouer(tache: dict) -> bytes:
    """Une tâche de commit jouée par le solveur guidé par le message, chaque pas lu par le pilote ; rend les pas (pickle compressé)."""
    from reflexion.environnement import Environnement
    from pilote.code_texte import attributs_ordonnes
    warnings.simplefilter("ignore", SyntaxWarning)
    code_commits.installer_controle_neutre()
    tk = _ETAT["tk"]
    try:
        monde, preparee = code_commits.monde_de_la_tache(tk, tache)
    except Exception as e:  # noqa: BLE001 — un rejeu sans texte d'après, une portée sans clé : la tâche est écartée, comptée
        return zlib.compress(pickle.dumps({"id": tache["id"], "split": tache["split"], "pas": [], "actions": [], "verdict": None,
                                           "exception": f"préparation : {type(e).__name__}: {str(e)[:200]}"}))
    ordre = None
    if _ETAT.get("ordre_tuteur"):                    # l'ordre du tuteur du cas 18 (`code_tuteurs.ordre_du_tuteur`) : définition avant lecture
        from pilote.code_tuteurs import ordre_du_tuteur
        preparee["morceaux"], ordre = ordre_du_tuteur(monde, preparee, tache["paquet"]["avant"], regle_5=_ETAT["ordre_tuteur"] != "sans_regle_5")
    preparee["morceaux"] = [(p, [attributs_ordonnes(o) for o in ops]) for p, ops in preparee["morceaux"]]
    if "typee" in _ETAT["traits"]:                   # la prose (commentaires) en dernier dans chaque portée (`code_typee.reordonner_prose`)
        from pilote.code_typee import renumeroter, reordonner_prose
        preparee["morceaux"] = renumeroter([(p, reordonner_prose(ops)) for p, ops in preparee["morceaux"]])
    env = Environnement(monde, preparee)
    rec = EnregistreurCommits(env, preparee, _ETAT["vocabulaire"], _ETAT["jetons"], _ETAT["alphabet"], _ETAT["tok"], _ETAT["traits"])
    erreur = None
    try:
        code_commits.solveur_commit_demande(rec, preparee)
    except Exception as e:  # noqa: BLE001 — compté
        erreur = f"{type(e).__name__}: {str(e)[:200]}"
    rendu = env.m.render_source(monde.attache, env.v_code)
    juge = code_commits.juger_fichier(rendu, tache["paquet"]["avant"], tache["paquet"]["apres"])
    verdict = env.verdict
    env.fermer()
    return zlib.compress(pickle.dumps({"id": tache["id"], "split": tache["split"], "pas": rec.pas, "actions": rec.actions,
                                       "verdict": verdict, "exception": erreur, "ast identique": juge["ast identique"], "ordre": ordre}))


# ═══════════════════════════════ la préparation ═══════════════════════════════

def preparer(ops_max: int | None, limite_train: int | None, alphabet_sur: int = 4000, traits: tuple = TRAITS, splits: tuple = ("train", "dev", "test"),
             vocabulaire_de_base: Path | None = None) -> list[dict]:
    """Le module takalaya, les tâches (CommitPackFT train / dev / test), le tokeniseur, l'alphabet, le vocabulaire ; rangés dans `_ETAT`.
    Avec le trait `typee`, la base du vocabulaire est celle des tâches fabriquées typées (`VOCABULAIRE_TYPE`) si elle existe."""
    from pilote.code_etat import Jetons
    from pilote.code_texte import alphabet as faire_alphabet
    from pilote.code_texte import valeurs_neuves
    from pilote.jetons import charger
    _ETAT["tk"] = code_commits.module_takalaya()
    tok = charger(TOKENISEUR)
    train_ops = operations_de_reference("commitpackft", {"train"}, ops_max, None)
    textes = [v for _, ops in train_ops[:alphabet_sur] for _, _, v in valeurs_neuves(ops)]
    alphabet = faire_alphabet(tok, textes)
    base = vocabulaire_de_base or (VOCABULAIRE_GRAPHE if "graphe" in traits else VOCABULAIRE_TYPE if "typee" in traits and VOCABULAIRE_TYPE.exists()
                                   else VOCABULAIRE_DE_BASE)
    vocabulaire = vocabulaire_etendu(base, valeurs_du_train(train_ops), alphabet)
    _ETAT.update(tok=tok, jetons=Jetons(tok), alphabet=alphabet, vocabulaire=vocabulaire, traits=frozenset(traits), base_du_vocabulaire=str(base))
    taches = code_commits.taches("commitpackft", {"train"}, ops_max, limite_train) if "train" in splits else []
    taches += code_commits.taches("commitpackft", {s for s in ("dev", "test") if s in splits}, ops_max, None)
    return taches


def main() -> None:
    parser = argparse.ArgumentParser(description="les démonstrations du pilote sur les commits (CommitPackFT)")
    parser.add_argument("--processus", type=int, default=20)
    parser.add_argument("--ops-max", type=int, default=40, help="fichiers dont le rejeu tient en N opérations (train, dev et test)")
    parser.add_argument("--limite-train", type=int, default=None)
    parser.add_argument("--sortie", type=Path, default=None, help="data/jeux/pilote/commits (tête texte) ou commits-typee (génération typée)")
    parser.add_argument("--typee", action="store_true", help="la génération typée (`code_typee.py`) : traits " + ",".join(TRAITS_TYPES))
    parser.add_argument("--splits", default="train,dev,test")
    parser.add_argument("--corpus", action="store_true", help="avec le trait `corpus` : les membres d'un module de la base de connaissance (P2)")
    parser.add_argument("--graphe", action="store_true", help="l'état en calque de travail (`code_graphe.EtatDemandeGraphe`, traits typee,graphe ; "
                        "vocabulaire de `code-v2-graphe`) ; sortie `commits-graphe`")
    parser.add_argument("--ordre-tuteur", nargs="?", const="complet", default=None, choices=("complet", "sans_regle_5"),
                        help="les opérations de chaque commit dans l'ordre du tuteur du cas 18 (`code_tuteurs.ordre_du_tuteur` : définition "
                        "avant lecture, nœud montré complet, corps jamais vidé) ; « sans_regle_5 » : les lier / délier d'un corps gardent leur ordre")
    parser.add_argument("--traits", default="", help="traits ajoutés à ceux du mode (`code_etat.TRAITS` : controle, noms, valeur_actuelle…), séparés par des virgules")
    parser.add_argument("--vocabulaire-de-base", type=Path, default=None,
                        help="le vocabulaire des tâches fabriquées dont partir (par défaut celui du mode : `code-v2-graphe` avec --graphe) ; "
                             "il doit porter les symboles d'arête des traits demandés (`arête:écrit`… pour `controle`)")
    arguments = parser.parse_args()
    arguments.sortie = arguments.sortie or (DOSSIER_GRAPHE if arguments.graphe else DOSSIER_TYPE if arguments.typee else DOSSIER)
    debut = time.perf_counter()
    traits = TRAITS_GRAPHE if arguments.graphe else (TRAITS_TYPES + (("corpus",) if arguments.corpus else ())) if arguments.typee else TRAITS
    traits = tuple(dict.fromkeys(traits + tuple(x for x in arguments.traits.split(",") if x)))
    taches = preparer(arguments.ops_max, arguments.limite_train, traits=traits, splits=tuple(arguments.splits.split(",")),
                      vocabulaire_de_base=arguments.vocabulaire_de_base)
    _ETAT["ordre_tuteur"] = arguments.ordre_tuteur
    print(f"{len(taches)} tâches ; alphabet {len(_ETAT['alphabet'])} jetons ; vocabulaire {len(_ETAT['vocabulaire'].symboles)} symboles ; "
          f"préparation {time.perf_counter() - debut:.0f} s", flush=True)
    arguments.sortie.mkdir(parents=True, exist_ok=True)
    _ETAT["vocabulaire"].ecrire(arguments.sortie / "vocabulaire.json")
    (arguments.sortie / "alphabet.json").write_text(json.dumps({str(k): v for k, v in _ETAT["alphabet"].items()}, ensure_ascii=False), encoding="utf-8")
    (arguments.sortie / "traits.json").write_text(json.dumps(sorted(_ETAT["traits"])), encoding="utf-8")
    par_split: dict[str, list] = {"train": [], "dev": [], "test": []}
    bilan: Counter = Counter()
    raisons: Counter = Counter()
    voies: Counter = Counter()
    exceptions = []
    with multiprocessing.get_context("fork").Pool(arguments.processus) as pool:
        for k, brut in enumerate(pool.imap(jouer, taches, chunksize=4)):
            t = pickle.loads(zlib.decompress(brut))
            bilan["tâches"] += 1
            if t["exception"]:
                bilan["exceptions"] += 1
                exceptions.append((t["id"], t["exception"]))
            bilan["ast identique (solveur)"] += bool(t.get("ast identique"))
            if t.get("ordre"):
                o = t["ordre"]
                bilan["ordre : tâches remises en ordre"] += bool(o["déplacées"])
                bilan["ordre : opérations déplacées"] += o["déplacées"]
                bilan["ordre : cycles"] += bool(o["cycle"])
                bilan["ordre : lus avant d'être définis (origine)"] += o["lus avant d'être définis (origine)"]
                bilan["ordre : lus avant d'être définis (proposé)"] += o["lus avant d'être définis (proposé)"]
            for p in t["pas"]:
                bilan["pas"] += 1
                bilan["décisions de texte"] += p.get("décisions de texte", 0)
                voies.update(p.get("voies") or {})
                if p["exclu"]:
                    bilan["pas exclus"] += 1
                    raisons[p["exclu"][:80]] += 1
                par_split[t["split"]].append(p)
            if (k + 1) % 500 == 0:
                print(f"  {k + 1}/{len(taches)} · {time.perf_counter() - debut:.0f} s · pas {bilan['pas']} · exclus {bilan['pas exclus']}", flush=True)
    for split, pas in par_split.items():
        with open(arguments.sortie / f"{split}.pkl", "wb") as f:
            pickle.dump(pas, f, protocol=pickle.HIGHEST_PROTOCOL)
    resume = {"tâches": len(taches), "ops_max": arguments.ops_max, "traits": sorted(_ETAT["traits"]), "bilan": dict(bilan),
              "voies des valeurs (pointée / pointée typée / éditée / texte / prose)": dict(voies), "base du vocabulaire": _ETAT.get("base_du_vocabulaire"),
              "pas par côté": {s: len(p) for s, p in par_split.items()}, "exclus, raisons": dict(raisons.most_common(40)),
              "exceptions (20 premières)": exceptions[:20], "symboles": len(_ETAT["vocabulaire"].symboles),
              "alphabet": len(_ETAT["alphabet"]), "secondes": round(time.perf_counter() - debut)}
    (arguments.sortie / "resume.json").write_text(json.dumps(resume, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(json.dumps(resume, ensure_ascii=False, indent=1, default=str)[:5000])


if __name__ == "__main__":
    main()
