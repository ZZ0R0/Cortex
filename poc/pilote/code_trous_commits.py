"""P3-b, pas 3 (2 novembre 2026) : le modèle de trous sur les vrais commits, le bon endroit donné.

À quoi ça sert : sur un commit réel, le pilote de F2 va au bon endroit mais n'y écrit pas la valeur neuve. Ici on lui DONNE l'endroit et on
mesure si le modèle de trous (P3-b, ou F4 pour témoin) produit la valeur. Une **valeur neuve** est celle de M1 (`mesures.couverture_code.
valeurs_situees`) : un texte qui apparaît dans le fichier d'après sur un nœud créé ou renommé par le commit.

Le trou d'une valeur neuve, sur un cas réel (CommitPackFT) : le commit change `parser.add_argument("--n", type=int)` en
`parser.add_argument("--n", type=int, default=10)`. La valeur neuve `default` (et `10`) est sur le nœud `argument_nommé` créé. On remonte de ce
nœud vers la racine du fichier d'après jusqu'au premier nœud Y dont le parent est apparié à un nœud du fichier d'avant (`differences.apparier`) :
ici Y = l'`argument_nommé`, son parent l'`appel` apparié. Le trou est posé dans le fichier d'AVANT (celui qui est dans la base `code-commitpackft`,
P2) : sous l'appel apparié, au rôle de Y (`mot_clé#2`) ; si l'avant a un nœud X à ce rôle, X est retiré (remplacement) ; sinon le trou est une
insertion. La cible est Y (types, attributs, feuilles du fichier d'après). Le contexte est le fichier d'avant tel quel : rien du commit n'y est.

Hors du périmètre (comptés) : une valeur hors d'une fonction (le pilote de trous ne travaille que dans un corps de fonction), un Y de plus de
12 nœuds, un Y qui contient un calque (lambda, compréhension), une valeur sur une définition de calque (`def nouveau_nom`).

Mesure, par valeur : **produite à sa place** (le squelette du trou est juste et la feuille de cette valeur a le bon texte) ; **écrite dans le
trou** (le texte est une des feuilles écrites, à n'importe quelle place) ; par trou : squelette juste, arbre identique.

Lancement : `cd poc && ./lancer.sh ../.venv/bin/python -m pilote.code_trous_commits --modele data/modeles/pilote-trous-p3b-g8m-300k.pt
--split dev --ouvriers 4` (CommitPackFT, ≤ 40 opérations) ; `--source cortex` (les 100 commits de Cortex : les fichiers d'avant sont écrits
dans une base à part, `trous-p3b/code-cortex-avant.rkyv`, construite une fois par `--construire-base-cortex`).
"""

from __future__ import annotations

import argparse
import gzip
import json
import sys
import time
import warnings
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

RACINE_POC = Path(__file__).resolve().parent.parent
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from pilote.code_trous_formes import DOSSIER_P3B, MESURES  # noqa: E402

BASE_CORTEX_AVANT = DOSSIER_P3B / "code-cortex-avant.rkyv"
TAILLE_MAX = 12


# ═══════════════════════════════ la base des fichiers d'avant de Cortex ═══════════════════════════════

def construire_base_cortex(ouvriers: int = 4, journal=print) -> dict:
    """Une base takalaya (`ingerer.ecrire_base`, la même ingestion que P2) avec, pour chaque commit de Cortex du partage (dev + test), un
    projet `<sha7>` qui contient le texte d'AVANT de ses fichiers Python modifiés."""
    from connaissance.ingerer import ecrire_base
    from pilote.code_commits import paquets_de_cortex
    par_commit: dict[str, dict] = defaultdict(dict)
    meta: dict[str, dict] = defaultdict(dict)
    for p in paquets_de_cortex({"dev", "test"}):
        if not p["chemin"].endswith(".py"):
            continue
        nom = p["sha"][:7]
        cle_ = f"{nom}/{p['chemin']}"
        par_commit[nom][cle_] = p["avant"]
        meta[nom][cle_] = {"numero": 0, "côté": p["split"], "commit": p["sha"]}
    unites = [{"nom": n, "modules": n, "sources": par_commit[n], "talons": [], "meta": meta[n]} for n in sorted(par_commit)]
    return ecrire_base("cortex-avant", unites, BASE_CORTEX_AVANT, ouvriers, journal=journal)


def ajouter_base_cortex(monde) -> None:
    """La base des fichiers d'avant de Cortex ajoutée au corpus du monde, avec son entrée de préparation : côté « dev » pour tous ses
    fichiers (aucune copie d'un commit vers un autre : seule la copie depuis le fichier même du trou passe le masque)."""
    from connaissance.recherche import Base
    from trous.generer import h64
    if "cortex-avant" in monde.corpus.par_nom:
        return
    b = Base(len(monde.corpus.bases), "cortex-avant", BASE_CORTEX_AVANT)
    monde.corpus.bases.append(b)
    monde.corpus.par_nom["cortex-avant"] = b
    monde.bases_par_nom["cortex-avant"] = b.numero
    n = len(b.fichiers)
    emp = np.array([h64(b.a.source(f["calque"]) or "") for f in b.fichiers], np.uint64)
    monde.prep["cortex-avant"] = {"empreinte": emp, "famille": np.arange(n, dtype=np.uint64) + (1 << 40), "autorise": np.ones(n, bool),
                                  "cote": np.ones(n, np.uint8)}


# ═══════════════════════════════ les trous d'un fichier de commit ═══════════════════════════════

class JeuAvecTables:
    """Le jeu de trous, avec les tables de fichier (imports, littéraux) des fichiers d'avant des commits, qui ne sont pas dans le jeu."""

    def __init__(self, jeu):
        self.jeu, self.tables = jeu, {}

    def table(self, base: str, fi: int):
        return self.tables.get((base, fi)) or self.jeu.table(base, fi)

    def __getattr__(self, nom):
        return getattr(self.jeu, nom)


def trous_d_un_fichier(monde, base: str, fi: int, paquet: dict, stats: Counter) -> list[dict]:
    """Les trous d'un fichier de commit : un par sous-arbre d'après Y qui porte au moins une valeur neuve (voir l'en-tête). Chaque trou est
    au format du jeu de P3 (ce que `CalqueDeTrou` et `jouer_trou_formes` lisent) avec, en plus, `valeurs` : [(indice de la feuille dans la
    cible, valeur, sorte de la valeur)]."""
    from code_python.differences import apparier
    from mesures.couverture_code import CLES_TEXTE, feuilles_du_noeud, sorte_de_valeur, valeurs_situees
    from trous.generer import Fichier, arbre_du_texte, calques_de_la_base, cible_typee, noeuds_de_la_base
    b = monde.corpus.par_nom[base]
    f = b.fichiers[fi]
    texte = b.a.source(f["calque"]) or ""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        avant = arbre_du_texte(f["chemin"], texte)
        apres = arbre_du_texte(f["chemin"], paquet["apres"])
    A, P = avant.noeuds, apres.noeuds
    paires = apparier(avant, apres)                      # id d'après → id d'avant
    vers_apres = {a: p for p, a in paires.items()}       # id d'avant → id d'après
    valeurs = valeurs_situees(avant, apres, paires)
    role_de_p = {e: r for x in apres.prefixe for r, e in P[x].parties}
    role_de_a = {e: r for x in avant.prefixe for r, e in A[x].parties}
    taille: dict[int, int] = {}
    contient_calque: dict[int, bool] = {}
    for x in reversed(apres.prefixe):
        taille[x] = 1 + sum(taille[e] for _, e in P[x].parties)
        contient_calque[x] = P[x].est_calque or any(contient_calque[e] for _, e in P[x].parties)
    groupes: dict[tuple, list] = defaultdict(list)
    for v in valeurs:
        stats["valeurs"] += 1
        n = v.get("nœud")
        if n is None or n not in P:
            stats["hors : sans nœud d'après"] += 1
            continue
        if P[n].est_calque:
            stats["hors : définition de calque"] += 1
            continue
        y = n
        while True:
            parent = P[y].parent
            if parent is None:
                y = None
                break
            if parent in paires:
                break
            y = parent
        if y is None:
            stats["hors : aucun parent apparié"] += 1
            continue
        if contient_calque[y]:
            stats["hors : dans un calque neuf (def, class, lambda) ou en contient un"] += 1
            continue
        if taille[y] > TAILLE_MAX:
            stats["hors : plus de 12 nœuds"] += 1
            continue
        groupes[(paires[P[y].parent], role_de_p[y], y)].append(v)
    trous = []
    calques = None
    tables_faites = False
    for (pa, role, y), vs in groupes.items():
        # le site dans l'avant : le parent apparié, le nœud X au même rôle s'il existe
        x = next((e for r, e in A[pa].parties if r == role), None)
        if x is not None and vers_apres.get(x, y) != y:
            # le nœud d'avant à ce rôle (rang compris) est encore dans l'après, apparié à un autre nœud : Y a été INSÉRÉ avant lui (la
            # liste a glissé d'un rang), il ne le remplace pas. Exemple : une instruction ajoutée en tête d'un corps de fonction ; l'ancienne
            # première instruction est toujours là, au rang 1. La retirer ferait un trou faux (et lui ferait porter une cible qui n'est pas la sienne).
            stats["insertion : nœud d'avant au même rang conservé"] += len(vs)
            x = None
        fonction = pa if A[pa].est_calque else A[pa].calque
        if fonction is None or not (A[fonction].est_calque and A[fonction].type == "fonction"):
            for _ in vs:
                stats["hors : pas dans un corps de fonction"] += 1
            continue
        if x is not None and (A[x].est_calque or any(A[z].est_calque for z in _sous_arbre(avant, x)[1:])):
            for _ in vs:
                stats["hors : contient un calque"] += 1
            continue
        if calques is None:
            calques = calques_de_la_base(b, f["calque"])
        fx = A[fonction]
        fn_base = calques.get(("fonction", fx.debut, fx.fin))
        if fn_base is None:
            for _ in vs:
                stats["hors : fonction absente de la base"] += 1
            continue
        membres = noeuds_de_la_base(b, fn_base)
        ordre_x = _sous_arbre(avant, x) if x is not None else []
        ids_base = [membres.get((A[z].type, A[z].debut, A[z].fin)) for z in ordre_x]
        parent_base = fn_base if pa == fonction else membres.get((A[pa].type, A[pa].debut, A[pa].fin))
        if parent_base is None or any(i is None for i in ids_base):
            for _ in vs:
                stats["hors : nœud d'avant absent de la base"] += 1
            continue
        # la cible : Y dans l'après, ses feuilles marquées « neuve » quand elles portent une valeur neuve
        ordre_y = _sous_arbre(apres, y)
        vs = [dict(v, clé="nom") if v["clé"] == "nom_neuf" else v for v in vs]       # un renommage écrit la feuille `nom`
        neuves = {(v["nœud"], v["clé"]) for v in vs}
        feuilles, index_de = [], {}
        for z in ordre_y:
            for k, val in feuilles_du_noeud(apres, z):
                index_de[(z, k)] = len(feuilles)
                feuilles.append({"nœud": z, "clé": k, "valeur": val, "origine": "neuve" if (z, k) in neuves else "portée", "sous": ""})
        cible = cible_typee(apres, ordre_y, role, feuilles)
        sorte_y = P[y].type
        if not tables_faites:
            Fi = Fichier(avant, f["chemin"], f["chemin"].endswith("__init__.py"))
            monde.jeu.tables[(base, fi)] = {"imports": Fi.imports, "noms": sorted(Fi.lies.get(avant.racine, {})),
                                            "littéraux": [[t_, A[i].debut] for i, t_ in Fi.litteraux]}
            tables_faites = True
        debut, fin = (A[x].debut, A[x].fin) if x is not None else (A[pa].debut, A[pa].debut)
        trous.append({
            "id": f"{base}:{fi}:{debut}:{sorte_y}:{'remplacement' if x is not None else 'insertion'}", "base": base, "fichier": fi,
            "chemin": f["chemin"], "projet": f["projet"],
            "fonction": {"nom": fx.attributs.get("nom", ""), "calque": fn_base, "début": fx.debut, "fin": fx.fin, "fichier_calque": f["calque"]},
            "trou": {"sorte": sorte_y, "type": A[x].type if x is not None else "⟨insertion⟩", "taille": len(ordre_y), "noeud": ids_base[0] if ids_base else None,
                     "parent": parent_base, "rôle": role, "type_parent": A[pa].type, "début": debut, "fin": fin},
            "cible": cible, "ids_base": ids_base, "reconstructible": True, "numéro": 0, "nature": "remplacement" if x is not None else "insertion",
            "texte_avant": avant.octets[debut:fin].decode("utf-8", "replace") if x is not None else "",
            "texte_apres": apres.octets[P[y].debut:P[y].fin].decode("utf-8", "replace"),
            "valeurs": [(index_de[(v["nœud"], v["clé"])], v["valeur"], sorte_de_valeur(apres, v)) for v in vs if (v["nœud"], v["clé"]) in index_de],
        })
        stats["valeurs dans un trou"] += len(vs)
    return trous


def _sous_arbre(arbre, x: int) -> list[int]:
    ordre, pile = [], [x]
    while pile:
        y = pile.pop()
        ordre.append(y)
        pile.extend(e for _, e in reversed(arbre.noeuds[y].parties))
    return ordre


# ═══════════════════════════════ jouer et compter ═══════════════════════════════

def compter(trou: dict, resultat: dict) -> dict:
    """Pour un trou joué : squelette juste, arbre identique, et pour chaque valeur neuve : produite à sa place, écrite dans le trou."""
    sq = resultat.get("squelette") or []
    ecrites = [fe.get("valeur") for n in sq for fe in n["feuilles"]]
    juste = bool(resultat.get("squelette juste"))
    sortie = {"squelette juste": juste, "arbre identique": bool(resultat.get("verdicts", {}).get("modèle", {}).get("strict")),
              "voie": resultat.get("voie"), "valeurs": []}
    for i, val, sorte in trou["valeurs"]:
        a_sa_place = juste and i < len(ecrites) and ecrites[i] == val
        sortie["valeurs"].append({"valeur": val, "sorte": sorte, "à sa place": a_sa_place, "écrite": val in ecrites})
    return sortie


def _ouvrier(args) -> list[dict]:
    source, paquets, chemin_p3b, chemin_f4, scinde = args
    import torch
    torch.set_num_threads(1)
    from pilote.code_trous import Monde
    from pilote.code_trous_formes import jouer_trou_formes, monde_p3b
    from pilote.code_trous_mesurer import jouer_trou
    from pilote.code_trous_reseau import charger_modele
    monde = monde_p3b()
    monde.jeu = JeuAvecTables(monde.jeu)
    if source == "cortex":
        ajouter_base_cortex(monde)
    reseau, _ = charger_modele(Path(chemin_p3b), "cpu")
    rmax = reseau.config["roles_d_arete"] - 1
    f4 = None
    if chemin_f4:
        f4_monde = Monde()
        f4_monde.corpus = monde.corpus
        f4_monde.bases_par_nom = monde.bases_par_nom
        f4_monde.prep = monde.prep
        f4_monde.jeu = monde.jeu
        f4_reseau, _ = charger_modele(Path(chemin_f4), "cpu")
        f4 = (f4_monde, f4_reseau, f4_reseau.config["roles_d_arete"] - 1)
    base = "cortex-avant" if source == "cortex" else "commitpackft"
    b = monde.corpus.par_nom[base]
    par_cle = {}
    for i, fch in enumerate(b.fichiers):
        par_cle[fch["numero"] if source == "commitpackft" else fch["chemin"]] = i
    sortie = []
    for p in paquets:
        stats = Counter()
        cle_ = p["numero"] if source == "commitpackft" else f"{p['sha'][:7]}/{p['chemin']}"
        fi = par_cle.get(cle_)
        enreg = {"paquet": cle_, "split": p["split"], "message": p.get("message", "")[:120], "trous": []}
        if fi is None:
            stats["fichier absent de la base"] += 1
            enreg["stats"] = dict(stats)
            sortie.append(enreg)
            continue
        try:
            trous = trous_d_un_fichier(monde, base, fi, p, stats)
        except Exception as e:  # noqa: BLE001
            stats["échec de l'analyse : " + type(e).__name__] += 1
            trous = []
        for t in trous:
            r = {"id": t["id"], "nature": t["nature"], "taille": t["trou"]["taille"], "sorte": t["trou"]["sorte"], "avant": t["texte_avant"][:200],
                 "après": t["texte_apres"][:200]}
            try:
                res = jouer_trou_formes(monde, reseau, t, rmax, "cpu", oracle=False, scinde=scinde)
                r["p3b"] = compter(t, res)
                r["p3b"]["écrit"] = [(fe["clé"], fe.get("valeur")) for n in res["squelette"] for fe in n["feuilles"]]
            except Exception as e:  # noqa: BLE001
                r["p3b"] = {"erreur": repr(e)[:160], "valeurs": [{"valeur": v, "sorte": s, "à sa place": False, "écrite": False} for _, v, s in t["valeurs"]]}
            if f4 is not None:
                try:
                    res4 = jouer_trou(f4[0], f4[1], t, f4[2], "cpu")
                    r["f4"] = compter(t, res4)
                except Exception as e:  # noqa: BLE001
                    r["f4"] = {"erreur": repr(e)[:160], "valeurs": [{"valeur": v, "sorte": s, "à sa place": False, "écrite": False} for _, v, s in t["valeurs"]]}
            enreg["trous"].append(r)
        enreg["stats"] = dict(stats)
        sortie.append(enreg)
    return sortie


def resumer(enregs: list[dict]) -> dict:
    stats = Counter()
    for e in enregs:
        stats.update(e["stats"])
    s = {"fichiers": len(enregs), "comptes": dict(sorted(stats.items())), "trous": sum(len(e["trous"]) for e in enregs)}
    for modele in ("p3b", "f4"):
        trous = [t for e in enregs for t in e["trous"] if modele in t]
        if not trous:
            continue
        vals = [v for t in trous for v in t[modele]["valeurs"]]
        par_sorte = defaultdict(lambda: [0, 0, 0])
        for v in vals:
            par_sorte[v["sorte"]][0] += 1
            par_sorte[v["sorte"]][1] += v["à sa place"]
            par_sorte[v["sorte"]][2] += v["écrite"]
        fichiers_tout = sum(1 for e in enregs if e["trous"] and all(v["à sa place"] for t in e["trous"] for v in t[modele]["valeurs"]))
        s[modele] = {"trous": len(trous), "squelette juste": sum(t[modele].get("squelette juste", False) for t in trous),
                     "arbre identique": sum(t[modele].get("arbre identique", False) for t in trous),
                     "valeurs dans un trou": len(vals), "produites à leur place": sum(v["à sa place"] for v in vals),
                     "écrites dans le trou": sum(v["écrite"] for v in vals),
                     "trous dont toutes les valeurs sont produites": sum(1 for t in trous if t[modele]["valeurs"] and all(v["à sa place"] for v in t[modele]["valeurs"])),
                     "fichiers dont toutes les valeurs en trou sont produites": fichiers_tout,
                     "par sorte de valeur (valeurs, à leur place, écrites)": {k: v for k, v in sorted(par_sorte.items(), key=lambda x: -x[1][0])},
                     "voie": dict(Counter(t[modele].get("voie") for t in trous))}
    return s


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--modele", type=Path, default=None)
    p.add_argument("--temoin-f4", type=Path, default=RACINE_POC / "data" / "modeles" / "pilote-trous-g2m.pt")
    p.add_argument("--source", default="commitpackft", choices=("commitpackft", "cortex"))
    p.add_argument("--split", default="dev")
    p.add_argument("--ops-max", type=int, default=40)
    p.add_argument("--ouvriers", type=int, default=4)
    p.add_argument("--limite", type=int, default=None)
    p.add_argument("--construire-base-cortex", action="store_true")
    p.add_argument("--scinde", action="store_true")
    a = p.parse_args()
    if a.construire_base_cortex:
        print(json.dumps(construire_base_cortex(a.ouvriers), ensure_ascii=False, indent=1, default=str))
        return
    import multiprocessing as mp
    from pilote.code_commits import paquets_de_commitpackft, paquets_de_cortex
    splits = set(a.split.split(","))
    paquets = paquets_de_cortex(splits) if a.source == "cortex" else paquets_de_commitpackft(splits, a.ops_max)
    paquets = [x for x in paquets if x["chemin"].endswith(".py")]
    if a.limite:
        paquets = paquets[: a.limite]
    parts = [paquets[k::a.ouvriers] for k in range(a.ouvriers)]
    t0 = time.perf_counter()
    with mp.get_context("spawn").Pool(a.ouvriers) as pool:
        enregs = [e for m in pool.map(_ouvrier, [(a.source, part, str(a.modele), str(a.temoin_f4) if a.temoin_f4 else None, a.scinde) for part in parts if part])
                  for e in m]
    s = resumer(enregs)
    s["secondes"] = round(time.perf_counter() - t0, 1)
    s["modèle"] = str(a.modele)
    nom = f"pilote.trous-p3b-commits.{a.source}.{a.split.replace(',', '+')}.{Path(a.modele).stem}"
    MESURES.mkdir(parents=True, exist_ok=True)
    (MESURES / f"{nom}.json").write_text(json.dumps(s, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    with gzip.open(MESURES / f"{nom}.jsonl.gz", "wt", encoding="utf-8") as f:
        for e in enregs:
            f.write(json.dumps(e, ensure_ascii=False, default=str) + "\n")
    print(json.dumps(s, ensure_ascii=False, indent=1, default=str))


if __name__ == "__main__":
    main()
