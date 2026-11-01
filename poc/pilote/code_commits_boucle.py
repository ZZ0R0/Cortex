"""Le pilote sur les vrais commits en boucle fermée (PLAN-REFLEXION §17) : il lit le message, agit seul dans l'environnement de la
réflexion (contrôle neutre : compilation seule), et le juge du protocole (`code_commits.py`) compare le fichier rendu au texte d'après.

Lancement : `cd poc && ../.venv/bin/python -m pilote.code_commits_boucle --modele data/modeles/pilote-commits-02m.pt --source commitpackft
--splits dev,test --processus 12` ; `--source cortex` pour les 100 commits de Cortex (dev 50, test 50 ; pytest par commit à la fin).

À quoi ça sert : `code_boucle.episode` fait jouer le pilote et relance les vérifications de la racine ; ici le pilote est
`PiloteCommits` (l'état avec la demande, le constructeur à tête texte), et le juge est celui du protocole commun avec le témoin : (3) le
fichier rendu a l'arbre `ast` du texte d'après ; (2) tous les fichiers `M` du commit l'ont ; (1) pytest du commit vert ; (4) le fichier
diffère et compile ; plus où le pilote a agi (bon endroit : une portée que la référence touche), le nombre de pas, le coût d'un pas, les
actions hors du masque, et pour chaque valeur écrite par la tête texte, si elle vient de morceaux pointés ou de jetons libres.
"""

from __future__ import annotations

import argparse
import json
import pickle
import time
import warnings
import zlib
from collections import Counter
from pathlib import Path

import numpy as np

from pilote import code_commits
from pilote.code_boucle import Pilote, charger_reseau, episode, executer_avec_delai, quantiles
from pilote.code_commits import DOSSIER, MESURES

_ETAT: dict = {}


class PiloteCommits(Pilote):
    """Le pilote (`code_boucle.Pilote`, inférence numpy de `code_rapide`) avec l'état `EtatDemande` et le constructeur `ConstructeurTexte`.
    Une décision de la tête texte est une décision comme les autres : ses candidats sont les morceaux permis, le réseau en pointe un."""

    def __init__(self, reseau, vocabulaire, jetons, alphabet: dict[int, str], tok, rapide: str | bool | None = "numpy"):
        super().__init__(reseau, vocabulaire, jetons, rapide)
        self.alphabet, self.tok = alphabet, tok

    def agir(self, env, obs: dict, couts: dict) -> tuple[str | None, dict]:
        return self.agir_rapide(env, obs, couts)

    def agir_rapide(self, env, obs: dict, couts: dict, choisir=None) -> tuple[str | None, dict]:
        from pilote.code_demande import EtatDemande
        from pilote.code_etat import K
        from pilote.code_texte import ConstructeurTexte
        t0 = time.perf_counter()
        etat = EtatDemande(env, obs, self.v, self.j, self.traits)
        c = ConstructeurTexte(env, etat, self.alphabet, self.tok)
        sortes = c.sortes_permises()
        couts["état"] += time.perf_counter() - t0
        if not sortes:
            return None, {"sortes": []}
        lignes = np.array(etat.lignes(), dtype=np.int32)
        pas = self.rapide.pas(lignes)
        pas.ajouter(K["sorte"], 0, None)
        cands = np.array([[-1, self.v.id(f"sorte:{s}"), 0, -1] for s in sortes], dtype=np.int64)
        scores, V = pas.scorer(cands)
        i = int(np.argmax(np.asarray(scores))) if choisir is None else choisir(scores)
        sorte = sortes[i]
        trace = {"sorte": sorte, "sortes": len(sortes), "décisions": [], "texte": []}
        precedent = V[i]
        c.commencer(sorte)
        while True:
            t2 = time.perf_counter()
            d = c.decision()
            if d is None:
                couts["état"] += time.perf_counter() - t2
                break
            lignes_hors, rangees = [], []
            for x in d.candidats:
                h = -1
                if x.noeud_hors is not None:
                    h = len(lignes_hors)
                    lignes_hors.append(etat.ligne_de_noeud(x.noeud_hors, role=x.role_hors))
                rangees.append((x.element, self.v.id(x.symbole), x.rang, h))
            couts["état"] += time.perf_counter() - t2
            rangees = np.array(rangees, dtype=np.int64)
            pas.hors(np.array(lignes_hors, dtype=np.int64) if lignes_hors else None)
            pas.ajouter(K[d.sorte], self.v.id(d.contexte), precedent)
            if len(rangees) == 1:
                V = pas.vecteurs(rangees)
                i = 0
                trace["forcées"] = trace.get("forcées", 0) + 1
            else:
                scores, V = pas.scorer(rangees)
                i = int(np.argmax(np.asarray(scores))) if choisir is None else choisir(scores)
            precedent = V[i]
            trace["décisions"].append((d.sorte, len(d.candidats)))
            if d.contexte == "mot:texte":                 # d'où vient chaque morceau d'un texte libre : pointé (élément) ou jeton
                x = d.candidats[i]
                trace["texte"].append("fin" if x.cle[0] == "fin_texte" else "pointé" if x.element >= 0 else "jeton")
            t4 = time.perf_counter()
            c.choisir(i)
            couts["état"] += time.perf_counter() - t4
        t5 = time.perf_counter()
        texte = c.texte()
        couts["état"] += time.perf_counter() - t5
        return texte, trace


def jouer(tache: dict) -> bytes:
    """Une tâche de commit jouée par le pilote dans un ouvrier ; rend son bilan (pickle compressé) : les critères par fichier, le rendu,
    où il a agi, la trajectoire."""
    import torch
    from reflexion.environnement import Environnement
    torch.set_num_threads(1)
    warnings.simplefilter("ignore", SyntaxWarning)
    code_commits.installer_controle_neutre()
    pilote = _ETAT["pilote"]
    p = tache["paquet"]
    try:
        monde, preparee = code_commits.monde_de_la_tache(_ETAT["tk"], tache)
    except Exception as e:  # noqa: BLE001 — un rejeu sans texte d'après : la tâche est comptée, écartée
        return zlib.compress(pickle.dumps({"id": tache["id"], "split": tache["split"], "exclue": f"{type(e).__name__}: {str(e)[:200]}"}))
    env = Environnement(monde, preparee)
    try:
        bilan = episode(env, pilote, pas_max=_ETAT.get("pas_max"), temps_max=_ETAT.get("temps_max", 600.0), mesurer_jetons=False)
        rendu = env.m.render_source(monde.attache, env.v_code)
        reference = code_commits.portees_de_reference(monde, preparee)
        pas = [{"action": x["action"], "retour": x["retour"]} for x in bilan["trajectoire"]]
        endroits = code_commits.endroits_d_une_trajectoire(pas, env)
    finally:
        env.fermer()
    bilan.update({"id": tache["id"], "famille": "commit", "split": tache["split"], "N": 0, "erreur": None, "sha": p["sha"],
                  "chemin": p["chemin"], "message": p["message"], "niveau": preparee["niveau"], "opérations": preparee["operations"],
                  "rendu": rendu, "avant": p["avant"], "après": p["apres"], **code_commits.juger_fichier(rendu, p["avant"], p["apres"]),
                  "portées de la référence": reference["noms"], "portées visées": endroits["portées visées"],
                  "sous-tâches": endroits["sous-tâches"],
                  "bon endroit": bool(set(endroits["portées visées"]) & set(reference["ids"] + [reference["fichier"]])),
                  "bonne fonction": bool(code_commits.unites_changees(p["avant"], rendu) & code_commits.unites_changees(p["avant"], p["apres"])),
                  "actions": Counter(x["sorte"] for x in bilan["trajectoire"] if x.get("sorte"))})
    return zlib.compress(pickle.dumps(bilan))


def resumer(bilans: list[dict], source: str, avec_pytest: bool) -> dict:
    """Les mesures de la boucle : les critères par fichier et par commit (`code_commits.resumer_*`), le coût d'un pas, les pas, les
    actions hors du masque, les sortes jouées."""
    sortie = {"fichiers": code_commits.resumer_fichiers(bilans), "commits": code_commits.resumer_commits(bilans, source, avec_pytest)}
    for split in sorted({b["split"] for b in bilans}):
        bs = [b for b in bilans if b["split"] == split]
        couts = [c for b in bs for c in b.get("coûts", [])]
        total = sum(c["total"] for c in couts) or 1
        sortes = Counter()
        for b in bs:
            sortes.update(b.get("actions", {}))
        sortie["fichiers"][split].update({
            "bonne fonction (lignes changées dans une unité de la référence)": sum(bool(b.get("bonne fonction")) for b in bs),
            "rendues fait": sum(b.get("verdict rendu") == "fait" for b in bs),
            "impasses": sum(bool(b.get("impasse")) for b in bs), "arrêtées par le temps": sum(b.get("impasse") == "temps" for b in bs),
            "actions refusées par l'environnement": sum(b.get("refusées", 0) for b in bs),
            "pas par tâche": quantiles([b["pas"] for b in bs]),
            "coût d'un pas (µs, hors lancer_tests)": {k: quantiles([c[k] for c in couts]) for k in couts[0]} if couts else {},
            "part du coût (%)": {k: round(100 * sum(c[k] for c in couts) / total, 1) for k in couts[0] if k != "total"} if couts else {},
            "sortes": dict(sortes.most_common()),
            "par taille (opérations de référence) : ast identiques / fichiers": {
                f"≤{b}": [sum(x["ast identique"] for x in bs if a < x["opérations"] <= b), sum(1 for x in bs if a < x["opérations"] <= b)]
                for a, b in ((0, 5), (5, 10), (10, 20), (20, 40), (40, 10 ** 6))}})
    return sortie


def main() -> None:
    parser = argparse.ArgumentParser(description="le pilote sur les vrais commits en boucle fermée")
    parser.add_argument("--modele", type=Path, required=True)
    parser.add_argument("--source", choices=("cortex", "commitpackft"), default="commitpackft")
    parser.add_argument("--splits", default="dev,test")
    parser.add_argument("--processus", type=int, default=12)
    parser.add_argument("--limite", type=int, default=None)
    parser.add_argument("--ops-max", type=int, default=None)
    parser.add_argument("--delai", type=float, default=900.0)
    parser.add_argument("--pas-max", type=int, default=None)
    parser.add_argument("--temps-max", type=float, default=600.0)
    parser.add_argument("--sans-pytest", action="store_true")
    parser.add_argument("--demonstrations", type=Path, default=DOSSIER, help="le dossier du vocabulaire et de l'alphabet")
    parser.add_argument("--sortie", type=Path, default=None)
    arguments = parser.parse_args()
    debut = time.perf_counter()
    from pilote.code_commits_demonstrations import TOKENISEUR
    from pilote.code_etat import Jetons, Vocabulaire
    from pilote.jetons import charger
    _ETAT["tk"] = code_commits.module_takalaya()
    splits = set(arguments.splits.split(","))
    liste = code_commits.taches(arguments.source, splits, arguments.ops_max, arguments.limite)
    reseau = charger_reseau(arguments.modele)
    dossier = Path(reseau.demonstrations) if reseau.demonstrations and (Path(reseau.demonstrations) / "alphabet.json").exists() else arguments.demonstrations
    vocabulaire = Vocabulaire.lire(dossier / "vocabulaire.json")
    alphabet = {int(k): v for k, v in json.loads((dossier / "alphabet.json").read_text(encoding="utf-8")).items()}
    tok = charger(TOKENISEUR)
    _ETAT["pilote"] = PiloteCommits(reseau, vocabulaire, Jetons(tok), alphabet, tok)
    _ETAT["pas_max"], _ETAT["temps_max"] = arguments.pas_max, arguments.temps_max
    print(f"{len(liste)} fichiers ({arguments.source}, {arguments.splits}) ; préparation {time.perf_counter() - debut:.0f} s", flush=True)
    bilans, exclues = [], []
    for k, (tache, brut) in enumerate(executer_avec_delai(liste, arguments.processus, arguments.delai, jouer)):
        if brut is None:
            p = tache["paquet"]
            bilans.append({"id": tache["id"], "split": tache["split"], "sha": p["sha"], "chemin": p["chemin"], "message": p["message"],
                           "niveau": "", "opérations": 0, "pas": 0, "rendu": p["avant"], "avant": p["avant"], "après": p["apres"],
                           **code_commits.juger_fichier(p["avant"], p["avant"], p["apres"]), "impasse": "temps", "exception": "tuée au délai",
                           "verdict rendu": None, "coûts": [], "trajectoire": [], "hors du masque": 0, "refusées": 0, "actions": {}})
            continue
        b = pickle.loads(zlib.decompress(brut))
        if b.get("exclue"):
            exclues.append((b["id"], b["exclue"]))
            continue
        bilans.append(b)
        if (k + 1) % 100 == 0:
            print(f"  {k + 1}/{len(liste)} · {time.perf_counter() - debut:.0f} s · ast identiques {sum(x['ast identique'] for x in bilans)} · "
                  f"faibles {sum(x['faible'] for x in bilans)}", flush=True)
    resume = {"modèle": str(arguments.modele), "paramètres": sum(p.numel() for p in reseau.parameters()), "source": arguments.source,
              "secondes": round(time.perf_counter() - debut), "exclues": exclues, **resumer(bilans, arguments.source, not arguments.sans_pytest)}
    nom = arguments.sortie or MESURES / f"pilote.commits-{arguments.source}.{arguments.modele.stem.removeprefix('pilote-')}.{arguments.splits.replace(',', '-')}"
    MESURES.mkdir(parents=True, exist_ok=True)
    Path(f"{nom}.json").write_text(json.dumps(resume, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    with open(f"{nom}.trajectoires.pkl", "wb") as f:
        pickle.dump(bilans, f)
    print(json.dumps({k: v for k, v in resume.items() if k != "exclues"}, ensure_ascii=False, indent=1, default=str)[:7000])


if __name__ == "__main__":
    main()


# ═══════════════════════════════ relire les bilans : d'où viennent les textes écrits ═══════════════════════════════

def analyser_textes(bilans: list[dict], vocabulaire) -> dict:
    """Pour chaque valeur textuelle écrite par le pilote dans un `créer` / `créer_calque` / `renommer` (clé `nom`, `texte`, `module`,
    `alias`, `lie`) : une constante du vocabulaire (un seul choix), un mot du message (pointé), ou un texte assemblé par la tête texte
    (morceaux pointés ou jetons) ; et parmi les textes assemblés, ceux que la référence voulait (une valeur neuve de la référence)."""
    from code_python.convention import lire_op, valeur_en_texte
    from pilote.code_demande import pieces_du_message
    from pilote.code_texte import CLES_TEXTE_LIBRE
    comptes: Counter = Counter()
    exemples: dict[str, list] = {"assemblés justes": [], "assemblés faux": []}
    for b in bilans:
        pieces = set(pieces_du_message(b.get("message", "")))
        voulues = Counter()
        try:
            import ast as ast_
            for n in ast_.walk(ast_.parse(b["après"])):
                if isinstance(n, ast_.Name):
                    voulues[n.id] += 1
                elif isinstance(n, (ast_.FunctionDef, ast_.ClassDef, ast_.AsyncFunctionDef)):
                    voulues[n.name] += 1
                elif isinstance(n, ast_.Attribute):
                    voulues[n.attr] += 1
                elif isinstance(n, ast_.Constant) and isinstance(n.value, str):
                    voulues[repr(n.value)] += 1
        except SyntaxError:
            pass
        for p in b.get("trajectoire", []):
            a = p["action"]
            if not a.startswith("<op>") or not p["retour"].startswith("ok"):
                continue
            try:
                o = lire_op(a)
            except Exception:  # noqa: BLE001
                continue
            valeurs = []
            if o["op"] in ("créer", "créer_calque"):
                valeurs += [(k, v) for k, v in (o.get("attributs") or {}).items() if k in CLES_TEXTE_LIBRE and isinstance(v, str)]
                if o["op"] == "créer_calque":
                    valeurs.append(("nom", o["nom"]))
            elif o["op"] == "renommer":
                valeurs.append(("nom_neuf", o["nom"]))
            for cle, v in valeurs:
                t = valeur_en_texte(v)
                comptes["valeurs écrites"] += 1
                if t in vocabulaire.constantes.get(cle, []):
                    comptes["constante du vocabulaire"] += 1
                elif v in pieces:
                    comptes["mot du message"] += 1
                else:
                    comptes["assemblée par la tête texte"] += 1
                    juste = bool(v in voulues or (cle == "texte" and v.strip("'\"") and any(v.strip("'\"") == x.strip("'\"") for x in voulues)))
                    comptes["assemblée et présente dans le texte d'après"] += juste
                    cle_ex = "assemblés justes" if juste else "assemblés faux"
                    if len(exemples[cle_ex]) < 25:
                        exemples[cle_ex].append((b["id"][:50], cle, v[:40], b["message"][:60]))
    return {**comptes, "exemples": exemples}
