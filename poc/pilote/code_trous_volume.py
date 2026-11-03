"""P3-d de PLAN-INTELLIGENCE : pousser la courbe du volume au-delà du million de trous.

À quoi ça sert : P3-c a montré que l'arbre identique du pilote de trous (`code_trous_formes`, `g2m` scindé) monte avec le nombre de trous
d'entraînement sans plateau (300 000 → 27,9 % au dev ; 1 000 000 → 32,3 %). Le jeu de P3 (`poc/data/jeux/trous/`) n'a que 1 014 046 trous
côté train : jusqu'à 7 par fonction. Le supplément de P3-d (`trous.generer --rang-min 7 --train-seulement`, écrit dans
`poc/data/trous/rangs-8-plus/`) prend les trous de rang 8 et au-delà des MÊMES fonctions du côté train (le tirage de P3 ne dépend pas du
nombre tiré : les rangs 1 à 7 sont ceux du jeu de P3, les rangs 8+ continuent la même suite). Exemple : une fonction de 40 nœuds candidats
a déjà ses 7 premiers trous dans le jeu de P3 ; son 8ᵉ trou est le candidat suivant au tour de rôle des sortes.

Ce module écrit les démonstrations de ces trous au format compact de P3-b (`code_trous_formes._ouvrier_demonstrations`, 5 Ko par trou),
puis leur variante scindée (`code_trous_formes.scinder`), dans `poc/data/jeux/pilote/trous-p3d/`, sous les noms `train-pNN-k.npz` (tranche
NN de 100 000 trous) et `train-pNNs-k.npz`. Le dossier reçoit aussi des liens vers les démonstrations scindées du million de P3-c
(`train-[a-l]s`), le dev et le test de P3-b et le vocabulaire de P3-c : un seul dossier pour l'entraînement
(`code_trous_reseau --dossier data/jeux/pilote/trous-p3d --train 'train-[a-l]s,train-p0[0-9]s'`).

L'ordre du tirage (`tirage_supplement`) : par rang croissant dans chaque sorte de trou, les sortes entrelacées au prorata de leur part dans le
train de P3 (tant qu'elles ne sont pas épuisées). Chaque fonction contribue ainsi le plus également possible à chaque million, et le premier
million supplémentaire a presque la répartition des sortes du dev.

Commandes (depuis `poc/`) : `./lancer.sh ../.venv/bin/python -m pilote.code_trous_volume demonstrations --tranche 0 --ouvriers 4` ;
`… scinder --tranches 0-9 --ouvriers 4` ; `… dossier` (les liens).
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path

import numpy as np

RACINE_POC = Path(__file__).resolve().parent.parent
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

SUPPLEMENT = RACINE_POC / "data" / "trous" / "rangs-8-plus"
DOSSIER_P3D = RACINE_POC / "data" / "jeux" / "pilote" / "trous-p3d"
DOSSIER_P3C = RACINE_POC / "data" / "jeux" / "pilote" / "trous-p3c"
DOSSIER_P3B = RACINE_POC / "data" / "jeux" / "pilote" / "trous-p3b"
TRANCHE = 100_000
GRAINE = 20261101


def parts_cibles(jeu_p3: Path = RACINE_POC / "data" / "jeux" / "trous") -> np.ndarray:
    """La part de chaque sorte de trou (appel, condition, boucle, affectation, argument, retour, expression) dans le train du jeu de P3 :
    [19,1 ; 12,0 ; 0,6 ; 16,0 ; 18,2 ; 9,9 ; 24,2] % — celles du dev à 1 point près."""
    x = np.load(Path(jeu_p3) / "index.npy")
    b = np.bincount(x["sorte"][x["cote"] == 0], minlength=7).astype(np.float64)
    return b / b.sum()


def tirage_supplement(dossier: Path = SUPPLEMENT) -> np.ndarray:
    """Les numéros (lignes de l'index du supplément) dans l'ordre de P3-d.

    Pourquoi pas le simple ordre des rangs : aux rangs 8+, les sortes rares d'une fonction sont épuisées (une fonction a un ou deux `return`,
    des dizaines de noms) ; le supplément est à 53 % des trous « expression » (24 % dans le jeu de P3) et à 1,4 % des « retour » (9,9 %). Pris
    dans l'ordre des rangs, le deuxième million d'entraînement déformerait la répartition des sortes vue par le réseau.

    L'ordre : dans chaque sorte, les trous mélangés (graine 20261101) puis rangés par rang croissant (tri stable) ; puis les sortes sont
    entrelacées au prorata de leur part dans le train de P3 (`parts_cibles`) — le i-ième trou d'une sorte de part p reçoit la clé
    (i + 0,5) / p, et l'on trie sur la clé. Une sorte épuisée laisse la place aux autres. Exemple : sur les 100 000 premiers, 24 % d'expressions,
    10 % de retours ; les retours s'épuisent vers 370 000 trous, les conditions vers 1 070 000, et la fin du supplément n'est plus que d'expressions."""
    from trous.jeu import JeuDeTrous
    jeu = JeuDeTrous(dossier)
    numeros = jeu.selection("train")
    np.random.RandomState(GRAINE).shuffle(numeros)
    numeros = numeros[np.argsort(jeu.index["rang"][numeros], kind="stable")]
    sortes = jeu.index["sorte"][numeros].astype(np.int64)
    parts = parts_cibles()
    cles = np.zeros(len(numeros))
    for s in range(len(parts)):
        m = np.flatnonzero(sortes == s)
        cles[m] = (np.arange(len(m)) + 0.5) / max(parts[s], 1e-9)
    return numeros[np.argsort(cles, kind="stable")]


def monde_supplement(dossier: Path = SUPPLEMENT):
    """Le monde de P3-b (`code_trous_formes.monde_p3b` : bases, règles, vocabulaire, table des sites) dont le jeu est le supplément."""
    from pilote.code_trous_formes import monde_p3b
    from trous.jeu import JeuDeTrous
    m = monde_p3b()
    m.jeu = JeuDeTrous(dossier)
    return m


def _avec_le_supplement(fonction, args):
    """Appelle une fonction d'ouvrier de `code_trous_formes` (qui ouvre son monde par `monde_p3b()`) avec le jeu du supplément."""
    import pilote.code_trous_formes as ctf
    origine = ctf.monde_p3b

    def monde(*a, **k):
        from trous.jeu import JeuDeTrous
        m = origine(*a, **k)
        m.jeu = JeuDeTrous(SUPPLEMENT)
        return m

    ctf.monde_p3b = monde
    try:
        return fonction(args)
    finally:
        ctf.monde_p3b = origine


def _ouvrier_demonstrations(args):
    from pilote.code_trous_formes import _ouvrier_demonstrations as ouvrier
    return _avec_le_supplement(ouvrier, args)


def _ouvrier_scinder(args):
    from pilote.code_trous_formes import scinder
    entree, sortie = args
    return scinder(Path(entree), Path(sortie), monde_supplement())


def nom_de_tranche(k: int) -> str:
    return f"train-p{k:02d}"


def demonstrations(tranche: int, ouvriers: int, journal=print) -> dict:
    """Les démonstrations compactes de la tranche `tranche` (trous [100 000 × tranche, 100 000 × (tranche + 1)) du tirage), un fichier
    `train-pNN-<k>.npz` par ouvrier ; résumé dans `train-pNN.resume.json`."""
    import multiprocessing as mp
    numeros = tirage_supplement()[tranche * TRANCHE:(tranche + 1) * TRANCHE]
    if not len(numeros):
        raise ValueError(f"tranche {tranche} vide")
    DOSSIER_P3D.mkdir(parents=True, exist_ok=True)
    nom = nom_de_tranche(tranche)
    taches = [(numeros[k::ouvriers].tolist(), DOSSIER_P3D / f"{nom}-{k}.npz") for k in range(ouvriers)]
    t0 = time.perf_counter()
    with mp.get_context("spawn").Pool(ouvriers) as pool:
        resultats = pool.map(_ouvrier_demonstrations, taches)
    total, exclus = Counter(), Counter()
    for r in resultats:
        total.update(r["comptes"])
        exclus.update(r["exclus"])
    from trous.jeu import JeuDeTrous
    rangs = JeuDeTrous(SUPPLEMENT).index["rang"][numeros]
    resume = {"tranche": tranche, "trous du tirage": [tranche * TRANCHE, int(tranche * TRANCHE + len(numeros))],
              "rangs": [int(rangs.min()), int(rangs.max())], "demandés": int(len(numeros)), "fichiers": [r["chemin"] for r in resultats],
              "comptes": dict(total), "exclus": dict(exclus), "secondes": round(time.perf_counter() - t0, 1), "ouvriers": ouvriers}
    (DOSSIER_P3D / f"{nom}.resume.json").write_text(json.dumps(resume, ensure_ascii=False, indent=1), encoding="utf-8")
    journal(json.dumps(resume, ensure_ascii=False))
    return resume


def scinder(tranches: list[int], ouvriers: int, journal=print) -> list[dict]:
    """`train-pNN-k.npz` → `train-pNNs-k.npz` (la variante scindée de P3-b) pour les tranches données."""
    import multiprocessing as mp
    taches = []
    for t in tranches:
        nom = nom_de_tranche(t)
        for f in sorted(DOSSIER_P3D.glob(f"{nom}-[0-9]*.npz")):
            k = f.stem.rsplit("-", 1)[1]
            sortie = DOSSIER_P3D / f"{nom}s-{k}.npz"
            if not sortie.exists():
                taches.append((str(f), str(sortie)))
    if not taches:
        return []
    with mp.get_context("spawn").Pool(min(ouvriers, len(taches))) as pool:
        r = pool.map(_ouvrier_scinder, taches)
    journal(json.dumps(r, ensure_ascii=False))
    return r


def dossier() -> list[str]:
    """Les liens du dossier d'entraînement de P3-d : le vocabulaire de P3-c, ses démonstrations scindées du million (`train-[a-l]s`), le dev
    et le test scindés de P3-b (`devs`, `tests`). Rien n'est copié ni déplacé."""
    DOSSIER_P3D.mkdir(parents=True, exist_ok=True)
    faits = []
    sources = [DOSSIER_P3C / "vocabulaire.json"] + sorted(DOSSIER_P3C.glob("train-[a-l]s-*.npz"))
    sources += sorted(DOSSIER_P3B.glob("devs-*.npz")) + sorted(DOSSIER_P3B.glob("tests-*.npz"))
    for src in sources:
        lien = DOSSIER_P3D / src.name
        if not lien.exists():
            lien.symlink_to(Path("..") / src.parent.name / src.name)
            faits.append(lien.name)
    return faits


def main() -> None:
    p = argparse.ArgumentParser(description="P3-d : les démonstrations des trous de rang 8+")
    sp = p.add_subparsers(dest="commande")
    d = sp.add_parser("demonstrations")
    d.add_argument("--tranche", type=int, required=True)
    d.add_argument("--ouvriers", type=int, default=4)
    s = sp.add_parser("scinder")
    s.add_argument("--tranches", required=True, help="ex. 0-9 ou 3,4")
    s.add_argument("--ouvriers", type=int, default=4)
    sp.add_parser("dossier")
    sp.add_parser("tirage")
    a = p.parse_args()
    if getattr(a, "ouvriers", 0) > 4:
        sys.exit("au plus 4 ouvriers (machine partagée)")
    if a.commande == "demonstrations":
        demonstrations(a.tranche, a.ouvriers)
    elif a.commande == "scinder":
        if "-" in a.tranches:
            x, y = a.tranches.split("-")
            tranches = list(range(int(x), int(y) + 1))
        else:
            tranches = [int(x) for x in a.tranches.split(",")]
        scinder(tranches, a.ouvriers)
    elif a.commande == "dossier":
        print(dossier())
    elif a.commande == "tirage":
        from trous.jeu import JeuDeTrous
        n = tirage_supplement()
        r = JeuDeTrous(SUPPLEMENT).index["rang"][n]
        so = JeuDeTrous(SUPPLEMENT).index["sorte"][n]
        for k in range(0, len(n), TRANCHE):
            b = np.bincount(so[k:k + TRANCHE], minlength=7)
            print(k // TRANCHE, int(r[k:k + TRANCHE].min()), int(r[k:k + TRANCHE].max()), (100 * b / b.sum()).round(1).tolist())


if __name__ == "__main__":
    main()
