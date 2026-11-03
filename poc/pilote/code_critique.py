"""Le critique appris du réessai (PLAN-REFLEXION §26, pas 3) : classer les K propositions d'un fichier AVANT de lancer les tests.

À quoi ça sert : le réessai (`code_kessais.py`) tire K trajectoires du pilote pour un fichier, chacune rend un texte ; le filtre (pytest du
commit, 0,3 à 70 s) les essaie dans l'ordre des tirages jusqu'au premier vert. Un critique qui note chaque proposition sans l'exécuter
permet d'essayer d'abord celles qui ont le plus de chances de passer : même nombre de verts, moins de pytest. Pour CommitPackFT (pas de
tests, le filtre « compile et diffère » ne sépare presque rien), le critique est le seul à pouvoir choisir entre deux propositions qui
compilent : là on mesure s'il choisit l'arbre identique.

**Ce que le critique voit (`traits_d_un_essai`), sans le texte d'après ni le verdict.** Trois groupes de traits, chacun avec un drapeau
« présent » (les trajectoires d'autres jeux n'ont pas tout) :
- le TIRAGE : la vraisemblance de la trajectoire selon le réseau (somme, moyenne et minimum des log-probabilités des décisions tirées,
  `code_kessais.choix_note`), et l'ACCORD des K essais — la part des K essais qui rendent le même texte, et le même arbre `ast`. Exemple :
  sur `setup.py` « Change version number to '1.0.3' », 5 essais sur 8 écrivent `'1.0.3'` et 3 recopient `'1.0.0'` : l'accord du premier
  texte est 5 / 8 ;
- la TRAJECTOIRE : le nombre de pas, les sortes jouées (comptes de `lire`, `op:copier`, `op:remplacer`, `op:créer`, `rembobiner`…), le
  verdict rendu, les refus, une impasse ;
- le RENDU, lu contre le fichier d'avant et le message : compile, diffère, lignes changées, unités (fonctions) changées, les jetons neufs
  (identifiants et littéraux présents dans le rendu et absents de l'avant) et la part d'entre eux qui sont un mot du message, une unité
  changée nommée dans le message.

**L'étiquette (`etiquette`).** Cortex : le filtre (pytest du commit) vert ; CommitPackFT : l'arbre identique (le juge), puisque son filtre
ne dit rien. Les fichiers triviaux (l'arbre d'avant est déjà celui d'après : un commit de commentaires) sont écartés : « ne rien faire »
y est juste et n'apprend rien. Les trajectoires des boucles c1–c3 (`pilote.commits-*.trajectoires.pkl`, une trajectoire au choix le plus probable par fichier) :
l'arbre identique ; P5 (`pilote.essais-*.trajectoires.pkl`, tâches fabriquées) : la tâche réussie.

**Le partage (`cote_du_critique`), par commit, sans fuite.** Le côté officiel (dev / test, celui du protocole du témoin) est gardé ; les
commits du côté dev sont coupés par l'empreinte de leur sha en « entraînement » (4 / 5) et « dev » (1 / 5) ; le test n'est jamais vu. Un même
commit joué à plusieurs températures ou par plusieurs modèles tombe toujours du même côté. `verifier_le_partage` lève une erreur si un sha
est de deux côtés.

**Le réseau (`Critique`)** : un perceptron à deux couches cachées (F → 64 → 64 → 1, 6 à 7 milliers de paramètres ; la borne était 0,5 M),
entraîné sur processeur par entropie croisée pondérée (les positifs sont rares).

**Les mesures (`mesurer`).** Sur chaque côté : l'aire sous la courbe ROC (la probabilité qu'un positif tiré au hasard soit mieux noté qu'un
négatif) ; la précision au premier rang (parmi les fichiers qui ont au moins un essai positif, la part où l'essai le mieux noté est positif) ;
la précision et le rappel au seuil choisi sur le dev. Puis, pour Cortex à K = 8 : les pytest lancés jusqu'au premier vert dans l'ordre des
tirages contre l'ordre du critique (`pytest_jusqu_au_vert`) — un texte déjà testé ou qui ne compile pas ne coûte pas de pytest ; le nombre
de fichiers verts est le même par construction (on teste jusqu'au premier vert, ou tout).

Lancement : `cd poc && ./lancer.sh ../.venv/bin/python -m pilote.code_critique --kessais 'data/mesures/pilote.kessais-*.trajectoires.pkl'
[--externes]` → `data/mesures/pilote.kessais-critique.json`, modèle `data/modeles/pilote-kessais-critique.pt`.
"""

from __future__ import annotations

import argparse
import functools
import glob
import hashlib
import json
import pickle
import re
import time
from collections import Counter
from pathlib import Path

import numpy as np

from pilote.code_commits import MESURES, RACINE_POC

MODELES = RACINE_POC / "data" / "modeles"
SORTES = ("lire", "ouvrir_sous_tâche", "op:copier", "op:remplacer", "op:créer", "op:lier", "op:délier", "op:renommer", "op:déplacer",
          "op:éditer", "rembobiner", "essayer", "rendre", "lancer_tests", "noter", "chercher")
JETON = re.compile(r"[A-Za-z_][A-Za-z0-9_]*|\d+(?:\.\d+)*|'[^'\n]{0,80}'|\"[^\"\n]{0,80}\"")


# ═══════════════════════════════ les traits ═══════════════════════════════

def empreinte(texte: str) -> str:
    return hashlib.sha256(texte.encode("utf-8")).hexdigest()[:16]


@functools.lru_cache(maxsize=4096)
def arbre(texte: str) -> str | None:
    """`code_commits.arbre`, gardé en mémoire (l'accord des K essais relit les mêmes textes K fois)."""
    from pilote.code_commits import arbre as arbre_
    return arbre_(texte)


def traits_du_rendu(message: str, avant: str, rendu: str) -> list[float]:
    """Le rendu lu contre l'avant et le message (11 traits). Exemple : avant `version='1.0.0'`, rendu `version='1.0.3'`, message « Change
    version number to '1.0.3' » → compile 1, diffère 1, une ligne changée, un jeton neuf (`'1.0.3'`) dont la part dans le message est 1."""
    import difflib
    from pilote.code_commits import mots_du_message, unites_changees
    compile_ = arbre(rendu) is not None
    differe = rendu != avant
    la, lr = avant.splitlines(), rendu.splitlines()
    changees = sum(max(i2 - i1, j2 - j1) for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, la, lr, autojunk=False).get_opcodes()
                   if op != "equal") if differe else 0
    unites = unites_changees(avant, rendu) if differe else set()
    mots = set(mots_du_message(message or "")) | set(re.findall(r"[A-Za-z0-9_][A-Za-z0-9_.\-/]*[A-Za-z0-9_]", message or ""))
    neufs = set(JETON.findall(rendu)) - set(JETON.findall(avant))
    dans_message = sum((j.strip("'\"") in mots) for j in neufs)
    litteraux = sum(j[:1] in "'\"" or j[:1].isdigit() for j in neufs)
    return [float(compile_), float(differe), float(np.log1p(changees)), float(np.log1p(len(unites))),
            float(len(rendu) / max(1, len(avant))), float(np.log1p(len(neufs))), float(np.log1p(dans_message)),
            float(dans_message / len(neufs)) if neufs else 0.0, float(np.log1p(litteraux)),
            float(any(u in mots for u in unites if u != "module")), float(changees == 0 and differe)]


def traits_de_trajectoire(e: dict) -> list[float]:
    """La trajectoire (6 + len(SORTES) traits) : pas, verdict, refus, impasse, exception, profondeur, puis les comptes des sortes."""
    sortes = Counter(s for s in e.get("sortes") or [] if s)
    return [float(np.log1p(e.get("pas", 0))), float(e.get("verdict rendu") == "fait"), float(bool(e.get("refusées"))),
            float(bool(e.get("impasse"))), float(bool(e.get("exception"))), float(e.get("profondeur max", 0) or 0)] + \
           [float(np.log1p(sortes.get(s, 0))) for s in SORTES]


def traits_du_tirage(e: dict, essais: list[dict]) -> list[float]:
    """Le tirage (6 traits) : log-probabilités (somme / 10, moyenne, minimum), nombre de décisions, accord des K essais (même texte, même
    arbre)."""
    lp = e.get("log-probas") or [0.0]
    textes = Counter(empreinte(x["rendu"]) for x in essais)
    arbres = Counter(arbre(x["rendu"]) for x in essais)
    k = max(1, len(essais))
    return [float(sum(lp)) / 10.0, float(np.mean(lp)), float(min(lp)), float(np.log1p(len(lp))),
            textes[empreinte(e["rendu"])] / k, arbres[arbre(e["rendu"])] / k]


N_RENDU, N_TRAJ, N_TIRAGE = 11, 6 + len(SORTES), 6
N_TRAITS = N_RENDU + N_TRAJ + N_TIRAGE + 4


def traits_d_un_essai(message: str | None, avant: str | None, e: dict, essais: list[dict] | None, source: str | None = None) -> np.ndarray:
    """Le vecteur d'un essai : rendu, trajectoire, tirage, puis trois drapeaux « présent » (rendu, tirage, trajectoire) et la source
    (1 pour Cortex : l'étiquette y est le filtre pytest, pas l'arbre identique)."""
    a_rendu = message is not None and avant is not None and e.get("rendu") is not None
    a_tirage = essais is not None and "log-probas" in e
    v = (traits_du_rendu(message, avant, e["rendu"]) if a_rendu else [0.0] * N_RENDU) + traits_de_trajectoire(e) + \
        (traits_du_tirage(e, essais) if a_tirage else [0.0] * N_TIRAGE) + [float(a_rendu), float(a_tirage), 1.0, float(source == "cortex")]
    return np.asarray(v, dtype=np.float32)


# ═══════════════════════════════ les exemples et le partage ═══════════════════════════════

def cote_du_critique(cle: str, cote_officiel: str) -> str:
    """« test » reste « test » ; un commit du côté dev va à « entraînement » ou « dev » par l'empreinte de sa clé (1 sur 5 au dev)."""
    if cote_officiel == "test":
        return "test"
    return "dev" if int(hashlib.sha256(cle.encode("utf-8")).hexdigest()[:8], 16) % 5 == 0 else "entraînement"


def etiquette(bilan: dict, e: dict) -> int:
    """Cortex avec tests : le filtre (pytest) vert ; sinon l'arbre identique."""
    if bilan.get("source") == "cortex" and bilan.get("avec pytest"):
        return int(bool(e["filtre"].get("ok")))
    return int(bool(e["juge"]["ast identique"]))


def exemples_des_kessais(chemins: list[Path]) -> list[dict]:
    """Un exemple par essai de chaque fichier de chaque mesure du réessai : traits, étiquette, côté, et de quoi refaire l'ordre des pytest."""
    sortie = []
    for chemin in chemins:
        mesure = Path(chemin).name.removesuffix(".trajectoires.pkl")
        with open(chemin, "rb") as f:
            bilans = pickle.load(f)
        for b in bilans:
            if not b.get("essais") or b["essais"][0]["juge"].get("trivial"):
                continue                       # un commit de commentaires : l'arbre d'avant est déjà celui d'après, rien à classer
            cle = f"{b.get('source')}:{b['sha']}"
            cote = cote_du_critique(cle, b["split"])
            for e in b["essais"]:
                sortie.append({"mesure": mesure, "source": b.get("source"), "cle": cle, "fichier": b["id"], "côté": cote, "i": e["i"],
                               "x": traits_d_un_essai(b["message"], b["avant"], e, b["essais"], b.get("source")), "y": etiquette(b, e),
                               "identique": int(bool(e["juge"]["ast identique"])), "trivial": bool(e["juge"].get("trivial")),
                               "filtre": e["filtre"].get("ok"), "pytest": bool(e["filtre"].get("pytest")),
                               "texte": empreinte(e["rendu"]), "compile": bool(e["juge"]["compile"]), "avec pytest": bool(b.get("avec pytest")),
                               "lp": float(sum(e.get("log-probas") or [0.0]))})
    return sortie


def exemples_externes(chemins_commits: list[Path], chemins_p5: list[Path]) -> list[dict]:
    """Les trajectoires d'une boucle au choix le plus probable (c1–c3, typées…) : rendu + trajectoire, étiquette = arbre identique ; P5 :
    trajectoire seule, étiquette = tâche réussie. Clé de partage : le sha (commits), l'id de la tâche (P5)."""
    sortie = []
    for chemin in chemins_commits:
        source = "cortex" if ".commits-cortex." in Path(chemin).name else "commitpackft"
        with open(chemin, "rb") as f:
            bilans = pickle.load(f)
        for b in bilans:
            if "rendu" not in b or "sha" not in b or b.get("trivial"):
                continue
            cle = f"{source}:{b['sha']}"
            e = {"rendu": b["rendu"], "sortes": [p.get("sorte") for p in b.get("trajectoire", [])], "pas": b.get("pas", 0),
                 "verdict rendu": b.get("verdict rendu"), "refusées": b.get("refusées"), "impasse": b.get("impasse"),
                 "exception": b.get("exception"), "profondeur max": b.get("profondeur max", 0)}
            sortie.append({"mesure": Path(chemin).name, "source": source, "cle": cle, "fichier": b["id"], "côté": cote_du_critique(cle, b["split"]),
                           "i": 0, "x": traits_d_un_essai(b["message"], b["avant"], e, None, source), "y": int(bool(b.get("ast identique"))),
                           "externe": True})
    for chemin in chemins_p5:
        with open(chemin, "rb") as f:
            bilans = pickle.load(f)
        for b in bilans:
            e = {"sortes": [p.get("sorte") for p in b.get("trajectoire", [])], "pas": b.get("pas", 0), "verdict rendu": b.get("verdict rendu"),
                 "refusées": b.get("refusées"), "impasse": b.get("impasse"), "exception": b.get("exception"),
                 "profondeur max": b.get("profondeur max", 0)}
            cle = f"p5:{b['id']}"
            sortie.append({"mesure": Path(chemin).name, "source": "p5", "cle": cle, "fichier": b["id"], "côté": cote_du_critique(cle, b["split"]),
                           "i": 0, "x": traits_d_un_essai(None, None, e, None), "y": int(bool(b.get("réussie"))), "externe": True})
    return sortie


def verifier_le_partage(exemples: list[dict]) -> dict:
    """Chaque clé (commit) d'un seul côté ; rend le compte des clés par côté. Lève ValueError sinon."""
    cotes: dict[str, set] = {}
    for x in exemples:
        cotes.setdefault(x["cle"], set()).add(x["côté"])
    doubles = [c for c, s in cotes.items() if len(s) > 1]
    if doubles:
        raise ValueError(f"fuite : {len(doubles)} commits de deux côtés, par exemple {doubles[:3]}")
    return dict(Counter(next(iter(s)) for s in cotes.values()))


# ═══════════════════════════════ le réseau ═══════════════════════════════

def critique(n_traits: int = N_TRAITS, cache: int = 64):
    import torch
    return torch.nn.Sequential(torch.nn.Linear(n_traits, cache), torch.nn.ReLU(), torch.nn.Dropout(0.1), torch.nn.Linear(cache, cache),
                               torch.nn.ReLU(), torch.nn.Linear(cache, 1))


def entrainer(exemples: list[dict], epoques: int = 300, graine: int = 20261102) -> tuple:
    """Le critique entraîné sur le côté « entraînement » (lot entier, Adam 3e-3, entropie croisée pondérée par la rareté des positifs) ;
    rend (réseau, moyenne, écart) — les traits sont centrés et réduits par les statistiques de l'entraînement."""
    import torch
    torch.manual_seed(graine)
    ent = [x for x in exemples if x["côté"] == "entraînement"]
    X = np.stack([x["x"] for x in ent])
    y = np.asarray([x["y"] for x in ent], dtype=np.float32)
    moyenne, ecart = X.mean(0), X.std(0) + 1e-6
    reseau = critique(X.shape[1])
    opt = torch.optim.Adam(reseau.parameters(), lr=3e-3, weight_decay=1e-4)
    poids = torch.tensor(max(1.0, (len(y) - y.sum()) / max(1.0, y.sum())))
    Xt, yt = torch.as_tensor((X - moyenne) / ecart), torch.as_tensor(y)
    perte = torch.nn.BCEWithLogitsLoss(pos_weight=poids)
    for _ in range(epoques):
        reseau.train()
        opt.zero_grad()
        p = perte(reseau(Xt).squeeze(-1), yt)
        p.backward()
        opt.step()
    reseau.eval()
    return reseau, moyenne, ecart


def noter(reseau, moyenne, ecart, exemples: list[dict]) -> np.ndarray:
    import torch
    if not exemples:
        return np.zeros(0)
    X = (np.stack([x["x"] for x in exemples]) - moyenne) / ecart
    with torch.no_grad():
        return reseau(torch.as_tensor(X.astype(np.float32))).squeeze(-1).numpy()


# ═══════════════════════════════ les mesures ═══════════════════════════════

def aire_roc(scores: np.ndarray, y: np.ndarray) -> float | None:
    """La probabilité qu'un positif tiré au hasard ait un score plus haut qu'un négatif (les égalités comptent pour moitié)."""
    pos, neg = scores[y == 1], scores[y == 0]
    if len(pos) == 0 or len(neg) == 0:
        return None
    rangs = np.argsort(np.argsort(np.concatenate([pos, neg]), kind="stable"), kind="stable") + 1.0
    # rangs moyens pour les égalités
    valeurs = np.concatenate([pos, neg])
    for v in np.unique(valeurs):
        m = valeurs == v
        if m.sum() > 1:
            rangs[m] = rangs[m].mean()
    return float((rangs[: len(pos)].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg)))


def par_fichier(exemples: list[dict], scores: np.ndarray) -> dict[tuple, list[tuple[dict, float]]]:
    groupes: dict[tuple, list] = {}
    for x, s in zip(exemples, scores):
        groupes.setdefault((x["mesure"], x["fichier"]), []).append((x, float(s)))
    for g in groupes.values():
        g.sort(key=lambda t: t[0]["i"])
    return groupes


def pytest_jusqu_au_vert(essais: list[tuple[dict, float]], ordre: list[int], seuil: float | None = None) -> tuple[int, bool]:
    """Les pytest lancés en essayant les propositions dans `ordre` jusqu'au premier filtre vert : un texte déjà essayé ou qui ne compile
    pas ne coûte rien ; avec `seuil`, une proposition notée sous le seuil n'est pas essayée. Rend (pytest lancés, vert trouvé)."""
    vus, lances = set(), 0
    for k in ordre:
        x = essais[k][0]
        if not x["compile"] or x["texte"] in vus or (seuil is not None and essais[k][1] < seuil):
            continue
        vus.add(x["texte"])
        lances += 1
        if x["filtre"]:
            return lances, True
    return lances, False


def seuil_de_garde(exemples: list[dict], scores: np.ndarray) -> float:
    """Le plus haut seuil qui garde TOUS les fichiers verts de Cortex de ces exemples (le dev) : pour chaque fichier vert, la meilleure note
    d'un de ses essais verts ; le seuil est la plus basse de ces notes."""
    meilleures = {}
    for x, s in zip(exemples, scores):
        if x["source"] == "cortex" and x["avec pytest"] and x["filtre"] and x["compile"]:
            cle = (x["mesure"], x["fichier"])          # un fichier vert de chaque mesure (un même fichier est joué par plusieurs mesures)
            meilleures[cle] = max(meilleures.get(cle, -np.inf), float(s))
    return min(meilleures.values()) if meilleures else -np.inf


def mesurer(exemples: list[dict], scores: np.ndarray, seuil: float | None = None, garde: float | None = None) -> dict:
    """Les mesures d'un côté (voir l'en-tête) ; `seuil` : celui du dev (sinon choisi ici au meilleur F1)."""
    y = np.asarray([x["y"] for x in exemples])
    sortie = {"essais": len(exemples), "positifs": int(y.sum()), "aire ROC": aire_roc(scores, y)}
    if seuil is None:
        meilleur = (-1.0, 0.0)
        for s in np.unique(scores):
            pred = scores >= s
            vp = int((pred & (y == 1)).sum())
            f1 = 2 * vp / max(1, pred.sum() + y.sum())
            if f1 > meilleur[0]:
                meilleur = (f1, float(s))
        seuil = meilleur[1]
    pred = scores >= seuil
    vp = int((pred & (y == 1)).sum())
    sortie.update({"seuil": seuil, "prédits positifs": int(pred.sum()), "vrais positifs": vp,
                   "précision": round(vp / max(1, pred.sum()), 3), "rappel": round(vp / max(1, y.sum()), 3)})
    groupes = par_fichier([x for x in exemples if not x.get("externe")], scores[[not x.get("externe") for x in exemples]])
    avec_positif = [g for g in groupes.values() if any(x["y"] for x, _ in g)]
    sortie["fichiers avec un essai positif"] = len(avec_positif)
    sortie["précision au premier rang (critique)"] = sum(max(g, key=lambda t: t[1])[0]["y"] for g in avec_positif)
    sortie["précision au premier rang (essai 0)"] = sum(g[0][0]["y"] for g in avec_positif)
    # le choix parmi K sans tests (CommitPackFT) : l'essai le mieux noté parmi ceux qui compilent, contre le premier qui compile (le filtre)
    cpf = [g for g in groupes.values() if g[0][0]["source"] == "commitpackft"]
    if cpf:
        def premier_compile(g):
            return next((x for x, _ in g if x["compile"] and x["filtre"]), g[0][0])
        sortie["CommitPackFT : arbre identique non trivial, filtre (premier qui compile et diffère)"] = sum(
            premier_compile(g)["identique"] and not premier_compile(g)["trivial"] for g in cpf)
        sortie["CommitPackFT : arbre identique non trivial, critique (le mieux noté)"] = sum(
            max(g, key=lambda t: t[1])[0]["identique"] and not max(g, key=lambda t: t[1])[0]["trivial"] for g in cpf)
        def meilleur_filtre(g, cle):          # parmi ceux que le filtre « compile et diffère » laisse passer, le meilleur selon `cle`
            passent = [(x, s) for x, s in g if x["filtre"]] or g
            return max(passent, key=cle)[0]
        sortie["CommitPackFT : arbre identique non trivial, critique parmi ceux qui passent le filtre"] = sum(
            meilleur_filtre(g, lambda t: t[1])["identique"] for g in cpf)
        sortie["CommitPackFT : arbre identique non trivial, règle log-probabilité parmi ceux qui passent le filtre"] = sum(
            meilleur_filtre(g, lambda t: t[0]["lp"])["identique"] for g in cpf)
        sortie["CommitPackFT : arbre identique non trivial, un essai parmi K (filtre parfait)"] = sum(
            any(x["identique"] and not x["trivial"] for x, _ in g) for g in cpf)
        sortie["CommitPackFT : fichiers"] = len(cpf)
    cortex = [g for g in groupes.values() if g[0][0]["source"] == "cortex" and g[0][0]["avec pytest"]]
    if cortex:
        tirage = [pytest_jusqu_au_vert(g, list(range(len(g)))) for g in cortex]
        crit = [pytest_jusqu_au_vert(g, sorted(range(len(g)), key=lambda k: -g[k][1])) for g in cortex]
        sortie["Cortex : fichiers à pytest"] = len(cortex)
        sortie["Cortex : verts (ordre des tirages · ordre du critique)"] = [sum(v for _, v in tirage), sum(v for _, v in crit)]
        sortie["Cortex : pytest lancés (ordre des tirages · ordre du critique)"] = [sum(n for n, _ in tirage), sum(n for n, _ in crit)]
        sortie["Cortex : pytest lancés sur les fichiers verts (tirages · critique)"] = [sum(n for n, v in tirage if v), sum(n for n, v in crit if v)]
        if garde is not None:
            filtre = [pytest_jusqu_au_vert(g, sorted(range(len(g)), key=lambda k: -g[k][1]), garde) for g in cortex]
            sortie["Cortex : critique comme garde (seuil du dev)"] = {"seuil": garde, "verts": sum(v for _, v in filtre),
                                                                     "pytest lancés": sum(n for n, _ in filtre)}
    return sortie


def main() -> None:
    parser = argparse.ArgumentParser(description="le critique appris du réessai : classer K propositions avant les tests")
    parser.add_argument("--kessais", default=str(MESURES / "pilote.kessais-*.trajectoires.pkl"), help="motif des mesures du réessai")
    parser.add_argument("--externes", action="store_true", help="ajouter à l'entraînement les boucles c1–c3 et P5")
    parser.add_argument("--epoques", type=int, default=300)
    parser.add_argument("--sortie", type=Path, default=None)
    arguments = parser.parse_args()
    debut = time.perf_counter()
    chemins = sorted(glob.glob(arguments.kessais))
    exemples = exemples_des_kessais([Path(c) for c in chemins])
    externes = []
    if arguments.externes:
        commits = sorted(glob.glob(str(MESURES / "pilote.commits-*.commits-graphe-c*.dev-test.trajectoires.pkl")))
        p5 = sorted(glob.glob(str(MESURES / "pilote.essais-*.trajectoires.pkl")))
        externes = exemples_externes([Path(c) for c in commits], [Path(c) for c in p5])
    tous = exemples + [x for x in externes if x["côté"] == "entraînement"]
    partage = verifier_le_partage(exemples + externes)
    reseau, moyenne, ecart = entrainer(tous, arguments.epoques)
    resume = {"mesures": [Path(c).name for c in chemins], "externes": arguments.externes, "exemples": len(exemples),
              "exemples externes à l'entraînement": sum(x["côté"] == "entraînement" for x in externes),
              "commits par côté": partage, "paramètres": sum(p.numel() for p in reseau.parameters()), "traits": N_TRAITS}
    dev = [x for x in exemples if x["côté"] == "dev"]
    notes_dev = noter(reseau, moyenne, ecart, dev)
    garde = seuil_de_garde(dev, notes_dev)
    m_dev = mesurer(dev, notes_dev, garde=garde)
    resume["dev"] = m_dev
    for cote in ("entraînement", "test"):
        xs = [x for x in exemples if x["côté"] == cote]
        resume[cote] = mesurer(xs, noter(reseau, moyenne, ecart, xs), m_dev["seuil"], garde)
    for cote in ("dev", "test"):        # par source et par mesure
        for source in ("cortex", "commitpackft"):
            xs = [x for x in exemples if x["côté"] == cote and x["source"] == source]
            if xs:
                resume[f"{cote} · {source}"] = mesurer(xs, noter(reseau, moyenne, ecart, xs), m_dev["seuil"], garde)
    for mesure in sorted({x["mesure"] for x in exemples}):      # le test, mesure par mesure (un fichier y est compté une fois)
        xs = [x for x in exemples if x["côté"] == "test" and x["mesure"] == mesure]
        if xs:
            resume[f"test · {mesure}"] = mesurer(xs, noter(reseau, moyenne, ecart, xs), m_dev["seuil"], garde)
    resume["secondes"] = round(time.perf_counter() - debut)
    nom = arguments.sortie or MESURES / f"pilote.kessais-critique{'-externes' if arguments.externes else ''}"
    Path(f"{nom}.json").write_text(json.dumps(resume, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    import torch
    MODELES.mkdir(parents=True, exist_ok=True)
    torch.save({"etat": reseau.state_dict(), "moyenne": moyenne, "ecart": ecart, "traits": N_TRAITS},
               MODELES / f"pilote-kessais-critique{'-externes' if arguments.externes else ''}.pt")
    print(json.dumps(resume, ensure_ascii=False, indent=1, default=str)[:8000])


if __name__ == "__main__":
    main()
