"""La mesure du témoin texte sur les tâches fabriquées du plan 3, avec le juge du pilote (`pilote/code_boucle.episode` et `critere`).

À quoi ça sert : le pilote (0,41 M, `pilote-code-v2ocr-02m.pt`) réussit 325 des 367 tâches de dev et de test du jeu v2 ; ce script fait
jouer les mêmes tâches au témoin texte (`taches.py`) et les juge de la même façon, pour une comparaison par famille.

**Le juge du pilote** (une tâche est RÉUSSIE quand les trois vérifications de la racine passent ET que l'issue est juste) :
1. **le contrôle du but** : les fonctions de `reflexion/controles.py` du gel `43544ba` (celui des mesures du pilote), appelées sur un
   environnement réduit (`EnvTexte`) qui rend, pour chaque fichier touché, le texte écrit par le système au lieu du texte que takalaya
   rend à travers la version. Exemple : pour `ajouter_paramètre`, `def valeur_en_texte(…, *, strict)` sans défaut et `strict=False` une
   fois à chacun des 7 appels, relus par `ast` ;
2. **la compilation** (`compile()`) de chaque fichier que le système a changé ;
3. **pytest** : `controles.lanceur` sur les `cibles_pytest` de la tâche, dans une copie de l'instantané `ae2d2a5` où les fichiers produits
   sont posés ; « ok » quand aucun test qui réussit sur le code de référence n'échoue (même module takalaya des tests, même cache) ;
4. **l'issue** (`code_boucle.critere`) : faute — la fonction changée est la fautive ET le fichier redevient le texte d'origine ; ordre — les
   fichiers redeviennent le texte d'origine ; nom mort — la décision est juste (retiré si et seulement si le nom est mort).

**Les mesures du protocole du témoin** en plus, par tâche : arbre `ast` identique au texte d'après pour chaque fichier touché ; mesure
faible (au moins un fichier changé, et tous compilent) ; texte identique à l'octet.

**Les systèmes** : `rien` (le texte d'avant rendu tel quel) ; `référence` (le texte d'après posé : le plafond du juge) ; `plafond-forme`
(les éditions de référence de chaque morceau, sauf celles qui dépassent la fenêtre de 2 048 jetons : le meilleur témoin possible dans
cette forme) ; `temoin-taches-04m`, `temoin-taches-2m` ; le pilote (verdicts repris de `pilote.code-v2ocr-02m.boucle.dev-test`) et le
solveur (verdicts du jeu v2, `data/jeux/reflexion-v2/*.jsonl.gz`).

Lancement : `cd poc && ./lancer.sh ../.venv/bin/python -m temoin.mesurer_taches --systemes rien reference plafond-forme
temoin-taches-04m temoin-taches-2m` (8 pytest à la fois au plus) ; `--commits-simples` : le sous-ensemble des commits simples (§4 du
rapport). Sorties : `data/mesures/temoin-taches.sorties-<système>.jsonl`, `data/mesures/temoin-taches.resultats.json`.
"""

from __future__ import annotations

import argparse
import ast
import difflib
import gzip
import json
import pickle
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from temoin.editions import FENETRE, appliquer, arbre, editions_de_reference, lignes, unites
from temoin.taches import CHEMIN_TOKENISEUR, FAMILLES, JEU_V2, MESURES, MODELES, charger_tokeniseur, lire_taches

PILOTE = MESURES / "pilote.code-v2ocr-02m.boucle.dev-test.trajectoires.pkl"
SHA_DU_GEL = "43544ba82f7e864998493b25c7714dfa826a3db7"
INSTANTANE = "ae2d2a56aee0"


# ═══════════════════════════════ le juge du pilote sur du texte ═══════════════════════════════

def installer_le_gel():
    """Le `reflexion` du gel `43544ba` (celui de `code_demonstrations.preparer("v2")`) en tête de `sys.path` ; rend `controles`."""
    from pilote import code_gel
    code_gel.installer(SHA_DU_GEL)
    from reflexion import controles
    return controles


class _Monde:
    def __init__(self, chemins: list[str]):
        self.chemins = chemins
        self.fichiers = {c: i for i, c in enumerate(chemins)}

    def chemin_du_fichier(self, f: int) -> str:
        return self.chemins[f]


class _Rendu:
    def __init__(self, textes: list[str]):
        self.textes = textes

    def render_source(self, f: int, version) -> str:
        return self.textes[f]


class _Cadre:
    def __init__(self, but: dict):
        self.sorte, self.args, self.cible = but["sorte"], but, None


class EnvTexte:
    """Ce que `controles.controle`, `controles.compiler` et le lanceur de pytest lisent d'un environnement : le contrôle de la tâche, les
    fichiers (chemin ↔ numéro), le texte de chaque fichier (ici, celui du système), les fichiers que le système a changés.

    Exemple : `EnvTexte(tache, {"poc/a.py": texte_produit})` ; `controles.controle(env, _Cadre(tache["but"]))` → (ok, détail)."""

    def __init__(self, tache: dict, produits: dict[str, str], lanceur=None):
        chemins = [f["chemin"] for f in tache["fichiers"]]
        self.monde = _Monde(chemins)
        self.m = _Rendu([produits[c] for c in chemins])
        self.v_code = None
        self.tache = {"contrôle": tache["contrôle"], "but": tache["but"]}
        avant = {f["chemin"]: f["avant"] for f in tache["fichiers"]}
        self._touches = [i for i, c in enumerate(chemins) if produits[c] != avant[c]]
        self.lanceur_de_tests = lanceur

    def fichiers_touches(self) -> list[int]:
        return self._touches


def lanceur_de_la_tache(controles, tache: dict):
    """Le lanceur de pytest de la tâche, construit comme `code_demonstrations.monde_de_la_tache` : faute et ordre — fichiers de départ =
    les textes d'avant (fautifs), référence = les textes d'origine, délai 60 s ; les autres — départ = référence = les textes d'avant."""
    copie = controles.DOSSIER / "instantanes" / INSTANTANE
    originaux = {f["chemin"]: f["avant"] for f in tache["fichiers"]}
    if tache["famille"] in ("faute", "ordre"):
        reference = {f["chemin"]: f["original"] for f in tache["fichiers"]}
        return controles.lanceur(copie, tache["cibles_pytest"], originaux, reference, delai=controles.DELAI_DE_RECHERCHE)
    return controles.lanceur(copie, tache["cibles_pytest"], originaux)


def issue_du_texte(tache: dict, produits: dict[str, str]) -> dict:
    """L'issue de `reflexion.jeu.issue_de`, lue sur le texte produit (le témoin n'a pas de journal) :
    - faute : « fonction corrigée = fautive » — les lignes d'avant que le système change sont toutes dans la fonction fautive (au moins
      une), « texte d'origine » — le fichier produit est le texte d'origine ;
    - ordre : « texte d'origine » — chaque fichier modifié par la fabrique redevient le texte d'origine ;
    - nom mort : « retiré » — le fichier ne définit plus le nom ; « décision juste » — retiré si et seulement si le nom est mort.
    Les autres familles : rien (le critère est alors vrai)."""
    from reflexion.controles import definit
    famille = tache["famille"]
    par_chemin = {f["chemin"]: f for f in tache["fichiers"]}
    if famille == "faute":
        f = par_chemin[tache["fichier"]]
        u = unites(f["avant"])
        changees = set()
        for tag, i1, i2, _, _ in difflib.SequenceMatcher(None, lignes(f["avant"]), lignes(produits[f["chemin"]]), autojunk=False).get_opcodes():
            if tag != "equal" and u:
                changees |= {u[min(i, len(u) - 1)] for i in range(i1, max(i2, i1 + 1))}
        fonction = tache["fonction"]
        dans = bool(changees) and all(x == fonction or x.endswith("." + fonction) for x in changees)
        return {"fonction corrigée = fautive": dans, "texte d'origine": produits[f["chemin"]] == f["original"]}
    if famille == "ordre":
        return {"texte d'origine": all(produits[c] == f["original"] for c, f in par_chemin.items() if f["avant"] != f["original"])}
    if famille == "nom_mort":
        try:
            retire = not definit(ast.parse(produits[tache["fichier"]]), tache["fonction"])
        except SyntaxError:
            return {"retiré": None, "décision juste": False}
        return {"retiré": retire, "décision juste": retire == (tache["vérité"] == "mort")}
    return {}


def critere(famille: str, issue: dict) -> bool:
    """`pilote/code_boucle.critere`, recopié (le même texte de règle)."""
    if not issue:
        return True
    if famille == "nom_mort":
        return bool(issue.get("décision juste"))
    return all(issue.values())


def juger(controles, tache: dict, produits: dict[str, str], avec_pytest: bool = True) -> dict:
    """Le juge du pilote et les mesures du protocole du témoin, pour une tâche et les textes produits (chemin → texte)."""
    fichiers = tache["fichiers"]
    par_fichier = []
    for f in fichiers:
        texte = produits[f["chemin"]]
        a = arbre(texte)
        par_fichier.append({"chemin": f["chemin"], "compile": a is not None, "changé": texte != f["avant"],
                            "arbre identique": a is not None and a == arbre(f["après"]), "texte identique": texte == f["après"]})
    env = EnvTexte(tache, produits, lanceur_de_la_tache(controles, tache) if avec_pytest else None)
    cadre = _Cadre(tache["but"])
    verifs = []
    try:
        ok, detail = controles.controle(env, cadre)
    except Exception as e:  # noqa: BLE001 — un texte qui casse le contrôle (un fichier qui ne se découpe plus) : échec
        ok, detail = False, f"{type(e).__name__}: {str(e)[:150]}"
    verifs.append(("contrôle", ok, detail[:200]))
    ok, detail, _ = controles.compiler(env)
    verifs.append(("compilation", ok, detail[:200]))
    tous_compilent = all(p["compile"] for p in par_fichier)
    if avec_pytest and tous_compilent:
        r = env.lanceur_de_tests(env)
        verifs.append(("pytest", r["ok"], r["détail"][:200]))
    elif avec_pytest:
        verifs.append(("pytest", False, "non lancé : un fichier ne compile pas"))
    issue = issue_du_texte(tache, produits)
    juge_ok = all(ok for _, ok, _ in verifs)
    return {"id": tache["id"], "famille": tache["famille"], "split": tache["split"], "juge": verifs, "issue": issue,
            "réussie": juge_ok and critere(tache["famille"], issue),
            "contrôle": verifs[0][1], "pytest": next((ok for s, ok, _ in verifs if s == "pytest"), None),
            "arbre identique": all(p["arbre identique"] for p in par_fichier),
            "texte identique": all(p["texte identique"] for p in par_fichier),
            "faible": any(p["changé"] for p in par_fichier) and tous_compilent, "compile": tous_compilent,
            "changé": any(p["changé"] for p in par_fichier), "fichiers": par_fichier}


# ═══════════════════════════════ les systèmes ═══════════════════════════════

def produire_reference(tache: dict) -> dict:
    return {f["chemin"]: f["après"] for f in tache["fichiers"]}


def produire_rien(tache: dict) -> dict:
    return {f["chemin"]: f["avant"] for f in tache["fichiers"]}


def produire_plafond_forme(tok, tache: dict) -> dict:
    """Les éditions de référence de chaque morceau de 512 jetons, sauf celles d'un morceau dont l'entrée et la sortie dépassent la
    fenêtre (le témoin y serait coupé)."""
    from temoin.jeu import entree, sortie
    from temoin.taches import morceaux_du_fichier
    sorties = {}
    for f in tache["fichiers"]:
        morceaux, ids = morceaux_du_fichier(tok, f["avant"])
        ref = editions_de_reference(f["avant"], f["après"], morceaux)
        par_morceau = [e if len(entree(tok, f["chemin"], tache["demande"], i)) + len(sortie(tok, e)) <= FENETRE else []
                       for i, e in zip(ids, ref.par_morceau)]
        sorties[f["chemin"]], _ = appliquer(f["avant"], morceaux, par_morceau)
    return sorties


def generateur(nom: str):
    """Le témoin `nom` (`data/modeles/<nom>.pt`) chargé avec le tokeniseur des tâches."""
    from temoin.generer import Generateur
    from temoin.jeu import ids_speciaux
    g = Generateur(MODELES / f"{nom}.pt", fraction_carte=0.35)
    g.tok = charger_tokeniseur(CHEMIN_TOKENISEUR)
    g.fin = ids_speciaux(g.tok)["<fin>"]
    return g


def produire_temoin(g, taches: list[dict]) -> tuple[list[dict], list[dict]]:
    """Tous les fichiers de toutes les tâches en un seul passage (`generer.produire` : les morceaux dans les mêmes lots) ; rend, par
    tâche, les textes produits et les éditions écrites."""
    from temoin.generer import produire
    fichiers = [{"chemin": f["chemin"], "message": t["demande"], "avant": f["avant"]} for t in taches for f in t["fichiers"]]
    produits = produire(g, fichiers)
    textes, details, k = [], [], 0
    for t in taches:
        n = len(t["fichiers"])
        ps = produits[k:k + n]
        k += n
        textes.append({f["chemin"]: p.texte for f, p in zip(t["fichiers"], ps)})
        details.append({"éditions": [p.editions for p in ps], "jetons écrits": sum(p.jetons_ecrits for p in ps),
                        "morceaux": sum(p.morceaux for p in ps), "mal formées": sum(p.mal_formes for p in ps),
                        "appliquées": sum(p.appliquees for p in ps), "introuvables": sum(p.introuvables for p in ps)})
    return textes, details


# ═══════════════════════════════ les références reprises ═══════════════════════════════

def verdicts_du_pilote() -> dict[str, dict]:
    with open(PILOTE, "rb") as f:
        return {b["id"]: {"réussie": b["réussie"], "juge": b["juge"], "split": b["split"], "famille": b["famille"],
                          "contrôle": any(s == "contrôle" and ok for s, ok, _ in b["juge"]),
                          "pytest": any(s == "pytest" and ok for s, ok, _ in b["juge"])} for b in pickle.load(f)}


def verdicts_du_solveur(ids: set[str]) -> dict[str, bool]:
    """Le solveur écrit à la main, d'après le jeu v2 : rendu « fait », dernier `lancer_tests` de la racine passé (s'il y en a un et qu'il
    n'a pas été suivi d'un `rembobiner` : un nom vivant est rendu sans test, ou après un essai de retrait jeté), et l'issue juste
    (`critere`). Sur les 367 tâches : 330, le chiffre du PLAN §12.6."""
    sortie = {}
    for split in ("train", "dev", "test"):
        with gzip.open(JEU_V2 / f"{split}.jsonl.gz", "rt", encoding="utf-8") as f:
            for ligne in f:
                t = json.loads(ligne)
                if t["id"] not in ids or t.get("erreur") is not None:
                    continue
                # le dernier `lancer_tests` de la racine, sauf si un `rembobiner` de la racine l'a suivi (l'essai jeté : le code est revenu
                # à l'état d'avant, comme un nom « écrit ailleurs » que le solveur essaie de retirer, voit casser, et garde)
                racine = [p for p in t["pas"] if p["profondeur"] == 0 and p["sorte"] in ("lancer_tests", "rembobiner")]
                dernier_test = next((p for p in reversed(racine) if p["sorte"] == "lancer_tests"), None)
                jete = bool(racine) and racine[-1]["sorte"] == "rembobiner"
                sortie[t["id"]] = (t["verdict"] == "fait" and (dernier_test is None or jete or dernier_test["retour"].startswith("ok"))
                                   and critere(t["famille"], t["issue"]))
    return sortie


# ═══════════════════════════════ les tableaux ═══════════════════════════════

def resumer(bilans: list[dict]) -> dict:
    """Par côté et par famille : réussies (juge du pilote), contrôle, pytest vert, arbre identique, texte identique, faible."""
    sortie = {}
    for split in ("dev", "test"):
        bs = [b for b in bilans if b["split"] == split]
        par = {}
        for famille in FAMILLES + ("toutes",):
            fs = [b for b in bs if famille == "toutes" or b["famille"] == famille]
            par[famille] = {"tâches": len(fs), **{k: sum(bool(b.get(k)) for b in fs) for k in
                                                  ("réussie", "contrôle", "pytest", "arbre identique", "texte identique", "faible", "compile", "changé")}}
        sortie[split] = par
    return sortie


def main() -> None:
    parser = argparse.ArgumentParser(description="le témoin texte sur les tâches fabriquées, juge du pilote")
    parser.add_argument("--systemes", nargs="+", default=["rien", "reference", "plafond-forme"])
    parser.add_argument("--splits", default="dev,test")
    parser.add_argument("--processus", type=int, default=8, help="pytest à la fois")
    parser.add_argument("--sans-pytest", action="store_true")
    parser.add_argument("--deux-passes", action="store_true", help="les témoins écrivent deux fois : sorties identiques ?")
    parser.add_argument("--sites", action="store_true", help="site par site, sur les sorties déjà écrites des `--systemes`")
    parser.add_argument("--tableau", action="store_true", help="les tableaux en markdown, depuis temoin-taches.resultats.json")
    parser.add_argument("--commits-simples", action="store_true", help="seulement le sous-ensemble des commits simples (rien n'est rejoué)")
    arguments = parser.parse_args()
    debut = time.time()
    if arguments.sites:
        controles = installer_le_gel()
        chemin = MESURES / "temoin-taches.resultats.json"
        resultats = json.loads(chemin.read_text(encoding="utf-8"))
        for systeme in arguments.systemes:
            resultats.setdefault(systeme, {})["sites"] = sites_justes(controles, systeme)
            print(systeme, json.dumps(resultats[systeme]["sites"], ensure_ascii=False), flush=True)
        chemin.write_text(json.dumps(resultats, ensure_ascii=False, indent=1), encoding="utf-8")
        return
    if arguments.tableau:
        print(tableau_markdown(json.loads((MESURES / "temoin-taches.resultats.json").read_text(encoding="utf-8"))))
        return
    if arguments.commits_simples:
        r = commits_simples()
        (MESURES / "temoin-taches.commits-simples.json").write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
        print(json.dumps(r, ensure_ascii=False, indent=1))
        return
    controles = installer_le_gel()
    taches = lire_taches(splits=set(arguments.splits.split(",")))
    taches = [t for t in taches if t["origine"] == "jeu"]
    print(f"{len(taches)} tâches", flush=True)
    resultats_chemin = MESURES / "temoin-taches.resultats.json"
    resultats = json.loads(resultats_chemin.read_text(encoding="utf-8")) if resultats_chemin.exists() else {}
    pilote = verdicts_du_pilote()
    ids = {t["id"] for t in taches}
    resultats["notes"] = {"tâches": len(taches), "dans les mesures du pilote": len(ids & set(pilote)),
                          "pilote sans tâche ici": sorted(set(pilote) - ids)}
    resultats["pilote-02m"] = resumer([{**v, "id": i} for i, v in pilote.items() if i in ids])
    solveur = verdicts_du_solveur(ids)
    resultats["solveur"] = resumer([{"id": t["id"], "split": t["split"], "famille": t["famille"], "réussie": solveur.get(t["id"], False)}
                                    for t in taches])
    resultats["solveur"]["absentes du jeu"] = sorted(ids - set(solveur))
    tok = charger_tokeniseur(CHEMIN_TOKENISEUR)
    for systeme in arguments.systemes:
        t0 = time.time()
        details = [None] * len(taches)
        if systeme == "rien":
            textes = [produire_rien(t) for t in taches]
        elif systeme == "reference":
            textes = [produire_reference(t) for t in taches]
        elif systeme == "plafond-forme":
            textes = [produire_plafond_forme(tok, t) for t in taches]
        else:
            g = generateur(systeme)
            textes, details = produire_temoin(g, taches)
            if arguments.deux_passes:
                textes2, _ = produire_temoin(g, taches)
                resultats.setdefault("deux passes", {})[systeme] = [sum(a == b for a, b in zip(textes, textes2)), len(textes)]
            del g
        secondes_production = round(time.time() - t0)
        print(f"[{systeme}] production {secondes_production} s ; jugement…", flush=True)
        with ThreadPoolExecutor(arguments.processus) as pool:
            bilans = list(pool.map(lambda tp: juger(controles, tp[0], tp[1], not arguments.sans_pytest), zip(taches, textes)))
        with open(MESURES / f"temoin-taches.sorties-{systeme}.jsonl", "w", encoding="utf-8") as f:
            for b, d, x in zip(bilans, details, textes):
                ligne = {**b, **(d or {})}
                ligne["empreintes"] = {c: hash_court(v) for c, v in x.items()}
                f.write(json.dumps(ligne, ensure_ascii=False) + "\n")
        resultats[systeme] = resumer(bilans)
        resultats[systeme]["secondes"] = {"production": secondes_production, "total": round(time.time() - t0)}
        if details[0] is not None:
            resultats[systeme]["jetons écrits (médiane, total)"] = [sorted(d["jetons écrits"] for d in details)[len(details) // 2],
                                                                    sum(d["jetons écrits"] for d in details)]
        resultats_chemin.write_text(json.dumps(resultats, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"[{systeme}] {json.dumps({s: resultats[systeme][s]['toutes'] for s in ('dev', 'test')}, ensure_ascii=False)}", flush=True)
    print(f"fini en {time.time() - debut:.0f} s", flush=True)


def hash_court(texte: str) -> str:
    import hashlib
    return hashlib.sha256(texte.encode("utf-8")).hexdigest()[:16]



def tableau_markdown(resultats: dict) -> str:
    """Les tableaux du rapport : par côté, une ligne par système, une colonne par famille (réussies au juge du pilote / tâches), puis,
    pour les systèmes mesurés ici, les autres critères sur toutes les familles."""
    ordre = [s for s in ("pilote-02m", "solveur", "rien", "temoin-taches-04m", "temoin-taches-2m", "plafond-forme", "reference")
             if s in resultats] + [s for s in resultats if s.startswith("temoin-taches-") and s not in ("temoin-taches-04m", "temoin-taches-2m")]
    sortie = []
    for split in ("dev", "test"):
        sortie.append(f"**{split}** — réussies au juge du pilote / tâches\n")
        sortie.append("| système | " + " | ".join(FAMILLES) + " | toutes |")
        sortie.append("|---|" + "---|" * (len(FAMILLES) + 1))
        for s in ordre:
            r = resultats[s][split]
            sortie.append(f"| {s} | " + " | ".join(f"{r[f]['réussie']} / {r[f]['tâches']}" for f in FAMILLES + ("toutes",)) + " |")
        sortie.append("")
        sortie.append(f"**{split}** — les autres critères, toutes familles\n")
        sortie.append("| système | contrôle du but | pytest vert | arbre identique | texte identique | faible (changé, compile) | compile | changé |")
        sortie.append("|---|---|---|---|---|---|---|---|")
        for s in ordre:
            r = resultats[s][split]["toutes"]
            if s == "solveur":
                continue
            cles = ("contrôle", "pytest") if s == "pilote-02m" else ("contrôle", "pytest", "arbre identique", "texte identique", "faible",
                                                                       "compile", "changé")
            sortie.append(f"| {s} | " + " | ".join(str(r[k]) for k in cles) + " | — " * (7 - len(cles)) + "|")
        sortie.append("")
    return "\n".join(sortie)


def sites_justes(controles, systeme: str) -> dict:
    """Site par site, pour paramètre, remplacement et renommage : chaque appel (ou occurrence) vérifié SEUL par la fonction de contrôle
    du juge sur le texte que le système a produit (recomposé depuis ses éditions enregistrées), et la définition (ou l'enveloppe).
    Exemple : une tâche paramètre à 4 appels dont le système a écrit la définition et 3 appels → 3 sites justes sur 4, 1 définition.
    Pour les témoins et « rien » seulement (les systèmes dont les sorties gardent les éditions ; « référence » n'en garde pas)."""
    from temoin.taches import morceaux_du_fichier
    tok = charger_tokeniseur(CHEMIN_TOKENISEUR)
    taches = {t["id"]: t for t in lire_taches(splits={"dev", "test"}) if t["origine"] == "jeu"}
    c = Counter()
    for ligne in (MESURES / f"temoin-taches.sorties-{systeme}.jsonl").open(encoding="utf-8"):
        b = json.loads(ligne)
        t = taches[b["id"]]
        if t["famille"] not in ("paramètre", "renommage", "remplacement"):
            continue
        produits = {}
        for f, es in zip(t["fichiers"], b.get("éditions") or [[] for _ in t["fichiers"]]):
            morceaux, _ = morceaux_du_fichier(tok, f["avant"])
            produits[f["chemin"]], _ = appliquer(f["avant"], morceaux, [[tuple(e) for e in m] for m in es])
        env = EnvTexte(t, produits)
        info = t["contrôle"]
        if t["famille"] == "paramètre":
            for site in info["sites"]:
                ok, _ = controles.controle_sites(env, [int(site)], "sites", controles.passe_le_mot_cle(info["nom"], info["valeur"]))
                c["paramètre : appels"] += 1
                c["paramètre : appels justes"] += ok
            c["paramètre : définitions"] += 1
            c["paramètre : définitions justes"] += controles.controle_definition(env)[0]
        elif t["famille"] == "remplacement":
            for site in info["sites"]:
                ok, _ = controles.controle_sites(env, [int(site)], "sites", controles.appelle(info["nouveau"]))
                c["remplacement : appels"] += 1
                c["remplacement : appels justes"] += ok
            c["remplacement : enveloppes"] += 1
            c["remplacement : enveloppes justes"] += controles.controle_enveloppe(env)[0]
        else:
            try:
                apres = controles.identifiants(produits[info["fichier"]])
            except Exception:  # noqa: BLE001 — un texte qui ne se découpe plus : aucune occurrence juste
                apres = []
            for rang in info["rangs"].values():
                c["renommage : occurrences"] += 1
                c["renommage : occurrences justes"] += (len(apres) == len(info["identifiants"]) and apres[rang][1] == info["nouveau"])
    return dict(c)


# ═══════════════════════════════ les commits les plus simples (sans rien rejouer) ═══════════════════════════════

def classer_fichier(message: str, avant: str, ops: list[dict]) -> dict:
    """Les valeurs neuves des opérations de référence d'un fichier (`pilote/code_texte.valeurs_neuves`), classées comme la mesure de
    couverture du pilote (`classer_valeur`) : « a1 message » (un mot du message), « a1 fichier » (un identifiant ou un littéral du
    fichier d'avant), « a2 composition » (2 ou 3 morceaux de ceux-là), « b jetons » (rien de cela).
    Exemple : « Change version to 1.0.0.dev4 » et `version='1.0.0.dev3'` → la valeur neuve `'1.0.0.dev4'` est « b jetons » pour le
    pilote (le mot du message est `1.0.0.dev4`, sans guillemets) ; un renommage `n` → `n_r` serait « a2 composition ».
    Rend : le nombre de valeurs neuves, le compte par catégorie, et deux drapeaux — `simple strict` (toutes « a1 ») et `simple`
    (toutes « a1 » ou « a2 »). Un fichier sans valeur neuve (des lignes retirées ou déplacées) est simple."""
    from pilote.code_demande import MOT
    from pilote.code_texte import classer_valeur, identifiants_du_texte, litteraux_du_texte, valeurs_neuves
    mots, idents, lits = set(MOT.findall(message)), identifiants_du_texte(avant), litteraux_du_texte(avant)
    classes = Counter(classer_valeur(cle, valeur, mots, idents, lits)[0] for cle, _, valeur in valeurs_neuves(ops))
    n = sum(classes.values())
    return {"valeurs neuves": n, **classes, "simple strict": classes["a1 message"] + classes["a1 fichier"] == n,
            "simple": classes["b jetons"] == 0}


def commits_simples() -> dict:
    """Le sous-ensemble des commits simples (voir `classer_fichier`) et, sur lui seul, les chiffres DÉJÀ mesurés du témoin
    (`temoin.sorties-*.jsonl`) et du pilote (`pilote.commits-*.trajectoires.pkl`) : rien n'est rejoué."""
    from pilote import code_commits
    sortie: dict = {}
    # les fichiers et leurs classes
    ops_cortex = {}
    for ligne in (code_commits.JEUX_CODE / "operations_git.jsonl").open(encoding="utf-8"):
        o = json.loads(ligne)
        ops_cortex[(o["sha"], o["chemin"])] = o.get("operations") or []
    classes = {}
    for p in code_commits.paquets_de_cortex({"dev", "test"}):
        classes[("cortex", p["sha"], p["chemin"])] = {**classer_fichier(p["message"], p["avant"], ops_cortex.get((p["sha"], p["chemin"]), [])),
                                                      "split": p["split"], "arbre changé": arbre(p["avant"]) != arbre(p["apres"])}
    numero_de = {}
    for ligne in (code_commits.JEUX_CODE / "operations_commitpackft.jsonl").open(encoding="utf-8"):
        o = json.loads(ligne)
        numero_de[(o["commit"], o["chemin"])] = o["numero"]
    ops_cpft = {}
    for ligne in (code_commits.JEUX_CODE / "operations_commitpackft.jsonl").open(encoding="utf-8"):
        o = json.loads(ligne)
        ops_cpft[o["numero"]] = o.get("operations") or []
    for p in code_commits.paquets_de_commitpackft({"dev", "test"}):
        classes[("cpft", p["numero"])] = {**classer_fichier(p["message"], p["avant"], ops_cpft[p["numero"]]), "split": p["split"],
                                          "arbre changé": arbre(p["avant"]) != arbre(p["apres"])}
    # les commits de Cortex : simples quand tous leurs fichiers M le sont
    commits = code_commits.commits_de_cortex()
    partage = code_commits.partage_de_cortex()
    par_commit: dict[str, list[dict]] = {}
    for (source, *cle), c in classes.items():
        if source == "cortex":
            par_commit.setdefault(cle[0], []).append(c)
    sortie["classes"] = {
        "cortex fichiers": {s: {"fichiers": sum(1 for k, c in classes.items() if k[0] == "cortex" and c["split"] == s),
                                "simples stricts": sum(1 for k, c in classes.items() if k[0] == "cortex" and c["split"] == s and c["simple strict"]),
                                "simples": sum(1 for k, c in classes.items() if k[0] == "cortex" and c["split"] == s and c["simple"]),
                                "sans valeur neuve": sum(1 for k, c in classes.items() if k[0] == "cortex" and c["split"] == s and not c["valeurs neuves"])}
                            for s in ("dev", "test")},
        "cortex commits": {s: {"commits": sum(1 for sha in par_commit if partage.get(sha) == s),
                               "simples stricts": sorted(sha[:7] for sha, cs in par_commit.items() if partage.get(sha) == s and all(c["simple strict"] for c in cs)),
                               "simples": sorted(sha[:7] for sha, cs in par_commit.items() if partage.get(sha) == s and all(c["simple"] for c in cs))}
                           for s in ("dev", "test")},
        "commitpackft fichiers": {s: {"fichiers": sum(1 for k, c in classes.items() if k[0] == "cpft" and c["split"] == s),
                                      "simples stricts": sum(1 for k, c in classes.items() if k[0] == "cpft" and c["split"] == s and c["simple strict"]),
                                      "simples": sum(1 for k, c in classes.items() if k[0] == "cpft" and c["split"] == s and c["simple"]),
                                      "sans valeur neuve": sum(1 for k, c in classes.items() if k[0] == "cpft" and c["split"] == s and not c["valeurs neuves"])}
                                  for s in ("dev", "test")}}
    # les systèmes, sur les sous-ensembles
    resultats_temoin = json.loads((MESURES / "temoin.resultats.json").read_text(encoding="utf-8"))
    systemes = {}
    for nom in ("rien", "voisin", "temoin-04m", "temoin-2m", "temoin-33m", "plafond"):
        lignes_ = [json.loads(l) for l in (MESURES / f"temoin.sorties-{nom}.jsonl").open(encoding="utf-8")]
        systemes[nom] = {}
        for d in lignes_:
            cle = ("cortex", d["sha"], d["chemin"]) if d["jeu"].startswith("cortex") else ("cpft", d["numero"])
            systemes[nom][cle] = {"arbre identique": d["arbre identique"], "texte identique": d["texte identique"], "faible": d["faible"],
                                  "compile": d["compile"]}
        verts = set()
        for s in ("cortex-dev", "cortex-test"):
            verts |= set(resultats_temoin.get(nom, {}).get(s, {}).get("pytest verts (sha)", []))
        systemes[nom]["pytest verts"] = verts
    for taille in ("02m", "2m"):
        nom = f"pilote-commits-{taille}"
        systemes[nom] = {}
        verts = set()
        for source in ("cortex", "commitpackft"):
            with open(MESURES / f"pilote.commits-{source}.commits-{taille}.dev-test.trajectoires.pkl", "rb") as f:
                for b in pickle.load(f):
                    if source == "cortex":
                        cle = ("cortex", b["sha"], b["chemin"])
                    else:
                        numero = numero_de.get((b["sha"], b["chemin"]))
                        if numero is None:
                            continue
                        cle = ("cpft", numero)
                    systemes[nom][cle] = {"arbre identique": b["ast identique"], "texte identique": b["rendu"] == b["après"],
                                          "faible": b["faible"], "compile": b["compile"]}
            if source == "cortex":
                j = json.loads((MESURES / f"pilote.commits-cortex.commits-{taille}.dev-test.json").read_text(encoding="utf-8"))
                for s in ("dev", "test"):
                    verts |= {sha for sha, ok, _ in j["commits"][s]["pytest détails"] if ok}
        systemes[nom]["pytest verts"] = verts
    # les fichiers mesurés par TOUS les systèmes (le témoin écarte 143 + 31 fichiers du test de CommitPackFT : Python 2, doublons du train)
    communs = set.intersection(*({k for k in res if isinstance(k, tuple)} for res in systemes.values()))
    tableau = {}
    for nom, res in systemes.items():
        ligne = {}
        for sous_ensemble, garder in (("cortex simples stricts", lambda k, c: k[0] == "cortex" and c["simple strict"]),
                                      ("cortex simples", lambda k, c: k[0] == "cortex" and c["simple"]),
                                      ("commitpackft test, tous", lambda k, c: k[0] == "cpft" and c["split"] == "test"),
                                      ("commitpackft test simples stricts", lambda k, c: k[0] == "cpft" and c["split"] == "test" and c["simple strict"]),
                                      ("commitpackft test simples stricts, arbre changé",
                                       lambda k, c: k[0] == "cpft" and c["split"] == "test" and c["simple strict"] and c["arbre changé"]),
                                      ("commitpackft test simples", lambda k, c: k[0] == "cpft" and c["split"] == "test" and c["simple"]),
                                      ("commitpackft test simples, arbre changé",
                                       lambda k, c: k[0] == "cpft" and c["split"] == "test" and c["simple"] and c["arbre changé"])):
            cles = [k for k, c in classes.items() if garder(k, c) and k in communs]
            ligne[sous_ensemble] = {"fichiers mesurés": len(cles), **{m: sum(bool(res[k][m]) for k in cles)
                                                                    for m in ("arbre identique", "texte identique", "faible", "compile")}}
        for niveau in ("simples stricts", "simples"):
            shas = [s for split in ("dev", "test") for s in sortie["classes"]["cortex commits"][split][niveau]]
            pleins = [s for s in shas if commits[next(x for x in commits if x.startswith(s))].get("tests")]
            ligne[f"cortex commits {niveau}"] = {"commits": len(shas), "avec tests": len(pleins),
                                                 "pytest verts": sorted(s for s in pleins if s in res["pytest verts"])}
        tableau[nom] = ligne
    sortie["systèmes"] = tableau
    return sortie


if __name__ == "__main__":
    sys.setrecursionlimit(10000)
    main()
