#!/usr/bin/env python3
"""Les démonstrations du pilote : les trajectoires de référence du modèle d'interaction (`intellect/interaction_trajectoires.py`, la
politique écrite) converties en suites d'actions POINTÉES, et la couverture du masque (PLAN-REFLEXION §9).

    cd poc && ../.venv/bin/python pilote/demonstrations.py --trajectoires data/jeux/interaction/train.jsonl.gz \\
        --base data/takalaya/2wiki-tout.rkyv --corpus data/corpus/2wiki-tout --sortie data/jeux/pilote/train --processus 12
    cd poc && ../.venv/bin/python pilote/demonstrations.py --trajectoires data/jeux/interaction/dev.oracle.jsonl.gz \\
        --base data/takalaya/2wiki-contextes.rkyv --corpus data/corpus/2wiki-contextes --sortie data/jeux/pilote/dev --processus 12

À quoi ça sert : le modèle actuel apprend à écrire `follow #317 director` ; le pilote apprend à choisir (follow, le nœud du slot 0, la
relation director) dans la liste que takalaya permet. Chaque requête de la trajectoire de référence est rejouée sur la base par un `Etat`
(les mêmes résultats, les mêmes graphies) et traduite en action pointée :

- `resolve Polish-Russian War (Film)` → l'intervalle de jetons de la question qui se relit exactement « Polish-Russian War (Film) » ;
- `follow #317 director` → (follow, le slot le plus récent dont le repère est `#317`, la relation director) ;
- `compare #69676 #212939`, `same …`, `duration …` → les deux slots ;
- la phrase `<say>` → `answer` (ou `refuse` si elle dit « I don't know »), puis la phrase en morceaux : chaque nom d'un nœud présent est un
  POINTEUR vers ce nœud (« The director of [slot 0] is [slot 1], whose mother is [slot 2]. ») ; le reste, des jetons.

**La couverture du masque** : chaque action de la référence est-elle dans ce que `Etat.permis` autorise à ce pas ? Les cas hors du masque
sont comptés par raison. Un seul est attendu, par construction : le `follow` vide (la référence essaie la relation sur le premier candidat
et ne trouve rien, puis passe au suivant) — le masque l'interdit, parce que takalaya sait d'avance que ce nœud n'a pas cette relation ; la
démonstration le saute (le pilote apprend à pointer directement le candidat qui a la relation, ou à refuser).

Sorties : `<sortie>.<k>.pkl` (une liste d'enregistrements, `modele.Encodeur` les lit) et `<sortie>.resume.json` (la couverture).
"""

from __future__ import annotations

import argparse
import gzip
import json
import pickle
import re
import sys
import time
from collections import Counter
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from pilote.etat import (A_DEUX_NOEUDS, ETENDUE_MAX, PAS_MAX, S_ANSWER, S_FOLLOW, S_REFUSE, S_RESOLVE, SORTES, Action, Disponibles,  # noqa: E402
                         Etat)
from pilote.jetons import FIN  # noqa: E402

REFUS = re.compile(r"\bi don'?t know\b", re.I)


def etendue_de_texte(etat: Etat, texte: str) -> tuple[int, int] | None:
    """L'intervalle de jetons de la question qui se relit exactement `texte` (le premier, le plus court) ; rien si aucun."""
    n = len(etat.jetons)
    cible = texte.strip()
    for i in range(n):
        for j in range(i, min(n, i + ETENDUE_MAX)):
            t = etat.texte_d_etendue(i, j)
            if t == cible:
                return i, j
            if len(t) > len(cible) + 2:
                break
    return None


def slot_du_repere(etat: Etat, repere: str, sauf: int | None = None) -> int | None:
    """Le slot le plus récent dont le repère est `repere` (« #317 », « $1 »), autre que `sauf` s'il y en a un autre."""
    for x in reversed(etat.noeuds):
        if x.repere == repere and x.slot != sauf:
            return x.slot
    return sauf if sauf is not None and etat.noeuds[sauf].repere == repere else None


def action_de_requete(etat: Etat, requete: str) -> tuple[Action | None, str]:
    """L'action pointée d'une requête de la référence, ou (rien, raison)."""
    mots = requete.split(None, 1)
    appel, reste = mots[0], (mots[1] if len(mots) > 1 else "")
    if appel == "resolve":
        e = etendue_de_texte(etat, reste)
        return (Action(S_RESOLVE, etendue=e), "") if e else (None, "intervalle introuvable dans la question")
    if appel == "follow":
        m = re.fullmatch(r"([#$]\d+)\s+(.+)", reste.strip())
        if not m:
            return None, "requête illisible"
        a = slot_du_repere(etat, m.group(1))
        if a is None:
            return None, "repère absent de l'état"
        if m.group(2) not in etat.index_relation:
            return None, "relation hors de la liste"
        return Action(S_FOLLOW, a=a, relation=etat.index_relation[m.group(2)]), ""
    if appel in ("compare", "same", "duration"):
        m = re.fullmatch(r"([#$]\d+)\s+([#$]\d+)", reste.strip())
        if not m:
            return None, "requête illisible"
        # deux chaînes qui finissent sur le même nœud (`same #175 #175`) : le second est le plus récent, le premier celui d'avant
        b = slot_du_repere(etat, m.group(2))
        a = slot_du_repere(etat, m.group(1), sauf=b)
        if a is None or b is None:
            return None, "repère absent de l'état"
        return Action(SORTES.index(appel), a=a, b=b), ""
    return None, "appel inconnu"


def raison_hors_masque(etat: Etat, permis, action: Action) -> str:
    """Pourquoi une action de la référence n'est pas permise."""
    if not permis.sortes[action.sorte]:
        if etat.pas >= PAS_MAX:
            return f"{SORTES[action.sorte]} : budget d'actions épuisé"
        return f"{SORTES[action.sorte]} : aucun argument permis (aucun nœud n'a de relation, aucune paire compatible)"
    if action.sorte == S_FOLLOW:
        x = etat.noeuds[action.a]
        if action.relation not in x.disponibles:
            return "follow vide (le nœud n'a pas cette relation dans la base)"
        return "follow déjà fait"
    if action.sorte in A_DEUX_NOEUDS:
        return f"{SORTES[action.sorte]} : nœuds non compatibles ou déjà faits"
    return "autre"


def segments_de_say(say: str, etat: Etat, tok) -> tuple[list[tuple[int, object]], int]:
    """La phrase en morceaux : (1, [slots]) pour un nom recopié d'un nœud présent (tous les slots qui ont ce texte), (0, id) pour un jeton,
    et (0, FIN) à la fin. Le plus long nom d'abord, entre deux limites de mot. Rend (morceaux, caractères recopiés)."""
    textes: dict[str, list[int]] = {}
    for x in etat.noeuds:
        if len(x.texte) >= 2:
            textes.setdefault(x.texte, []).append(x.slot)
    ordre = sorted(textes, key=len, reverse=True)
    morceaux: list[tuple[int, object]] = []
    courant = []
    recopies = 0
    i = 0

    def vider():
        if courant:
            morceaux.extend((0, t) for t in tok.encode("".join(courant)).ids)
            courant.clear()
    while i < len(say):
        pris = None
        if i == 0 or not say[i - 1].isalnum():
            for t in ordre:
                if say.startswith(t, i) and (i + len(t) == len(say) or not say[i + len(t)].isalnum()):
                    pris = t
                    break
        if pris is not None:
            vider()
            morceaux.append((1, list(textes[pris])))
            recopies += len(pris)
            i += len(pris)
        else:
            courant.append(say[i])
            i += 1
    vider()
    morceaux.append((0, FIN))
    return morceaux, recopies


def decision_enregistree(etat: Etat, permis, action: Action) -> tuple:
    """La décision d'un pas, avec ce que le masque permettait pour la sorte choisie (l'entraînement en a besoin) : (sorte, a, b, relation,
    début, fin, sortes permises en bits, slots permis en premier, slots permis en second, relations permises)."""
    s = action.sorte
    bits = sum(1 << k for k, ok in enumerate(permis.sortes) if ok)
    m_a, m_b, m_rel = [], [], []
    if s == S_FOLLOW:
        m_a, m_rel = list(permis.noeuds_follow), list(permis.relations[action.a])
    elif s in A_DEUX_NOEUDS:
        m_a, m_b = list(permis.premiers[s]), list(permis.seconds[(s, action.a)])
    debut, fin = action.etendue if action.etendue else (-1, -1)
    return (s, action.a, action.b, action.relation, debut, fin, bits, m_a, m_b, m_rel)


def convertir(ex, dispo: Disponibles, tok, t: dict) -> tuple[dict | None, Counter]:
    """Une trajectoire de référence → un enregistrement (voir le docstring du module) et ses comptes de couverture."""
    c = Counter()
    if not t.get("texte"):
        c["sans trajectoire (hors politique)"] += 1
        return None, c
    etat = Etat(t["question"], ex, tok, dispo)
    decisions = []
    for requete, attendu in t["appels"]:
        c["pas de la référence"] += 1
        action, raison = action_de_requete(etat, requete)
        permis = etat.permis()
        if action is None or not permis.contient(action):
            raison = raison or raison_hors_masque(etat, permis, action)
            c[f"hors masque : {raison}"] += 1
            if attendu == "none" or attendu.startswith("error"):
                # la référence essaie une action dont le résultat est vide ou une erreur (une relation que la base n'a pas pour ce nœud,
                # une relation que la table ne porte pas : « presenter ») ; le masque l'interdit d'avance : le pas est sauté
                c["sautés (résultat vide ou erreur)"] += 1
                continue
            return None, c
        c["dans le masque"] += 1
        decisions.append(decision_enregistree(etat, permis, action))
        r = etat.jouer(action)
        if r.texte != attendu:
            c["résultat différent de la référence"] += 1
    fin = S_REFUSE if REFUS.search(t["say"]) else S_ANSWER
    permis = etat.permis()
    c["décisions finales"] += 1
    if not permis.sortes[fin]:
        c[f"hors masque : {SORTES[fin]} non permis"] += 1
        return None, c
    c["dans le masque (finales)"] += 1
    decisions.append(decision_enregistree(etat, permis, Action(fin)))
    say, recopies = segments_de_say(t["say"], etat, tok)
    c["caractères de phrase"] += len(t["say"])
    c["caractères recopiés d'un nœud"] += recopies
    rec = {"question": t["question"], "type": t["type"], "issue": t["issue"], "attendu": t["attendu"], "q": list(etat.jetons),
           "blocs": etat.blocs(), "decisions": decisions, "say": say}
    return rec, c


_TRAVAIL: dict = {}


def executeur_sur_archive(chemin_base: Path, corpus: Path, natures: bool = False):
    """L'exécuteur des requêtes sur la base ouverte par `takalaya.Archive.open` (mmap, sans copie en mémoire) et ses graphies ; avec
    `natures`, chaque valeur de `follow` porte sa nature (le monde B des égalités, PLAN-AGENT §9.10)."""
    import takalaya
    from intellect.requetes import Executeur, Graphies
    base = takalaya.Archive.open(str(chemin_base))
    titres = Path(f"{corpus}.titres.txt").read_text(encoding="utf-8").splitlines()
    return Executeur(base, Graphies.depuis_fichier(Path(chemin_base).with_suffix(".graphies.json")), titres=titres, natures=natures)


def _initialiser(chemin_base: str, corpus: str, chemin_tok: str, natures: bool = False) -> None:
    from pilote.jetons import charger
    ex = executeur_sur_archive(Path(chemin_base), Path(corpus), natures)
    _TRAVAIL.update(ex=ex, dispo=Disponibles(ex), tok=charger(Path(chemin_tok)))


def _convertir(t: dict):
    try:
        return convertir(_TRAVAIL["ex"], _TRAVAIL["dispo"], _TRAVAIL["tok"], t)
    except Exception as erreur:          # compté, pas fatal
        return None, Counter({f"erreur : {type(erreur).__name__}": 1})


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--trajectoires", type=Path, required=True)
    p.add_argument("--base", type=Path, required=True)
    p.add_argument("--corpus", type=Path, required=True)
    p.add_argument("--tokeniseur", type=Path, default=RACINE_POC / "data" / "modeles" / "pilote.tokeniseur.json")
    p.add_argument("--sortie", type=Path, required=True, help="préfixe : <sortie>.<k>.pkl et <sortie>.resume.json")
    p.add_argument("--processus", type=int, default=8)
    p.add_argument("--limite", type=int, default=None)
    p.add_argument("--par-fichier", type=int, default=20000)
    p.add_argument("--natures", action="store_true", help="monde B des égalités : la nature de chaque valeur de follow (trajectoires *.mondeB)")
    args = p.parse_args(argv)
    t0 = time.time()
    args.sortie.parent.mkdir(parents=True, exist_ok=True)
    total = Counter()
    lot, k = [], 0
    import itertools
    import multiprocessing as mp
    ctx = mp.get_context("fork")
    # les ouvriers sont créés AVANT de lire les trajectoires : ils n'en héritent pas (la mémoire reste celle d'un exécuteur par ouvrier)
    with ctx.Pool(args.processus, initializer=_initialiser, initargs=(str(args.base), str(args.corpus), str(args.tokeniseur), args.natures)) as pool, \
            gzip.open(args.trajectoires, "rt", encoding="utf-8") as f:
        trajectoires = (json.loads(x) for x in itertools.islice(f, args.limite))
        for n, (rec, c) in enumerate(pool.imap(_convertir, trajectoires, chunksize=64)):
            total.update(c)
            total["enregistrements"] += rec is not None
            if rec is not None:
                lot.append(rec)
            if len(lot) >= args.par_fichier:
                pickle.dump(lot, open(f"{args.sortie}.{k}.pkl", "wb"))
                lot, k = [], k + 1
            if (n + 1) % 10000 == 0:
                print(f"  {n + 1:,} · {time.time() - t0:.0f} s · {total['enregistrements']:,} enregistrements", flush=True)
    if lot:
        pickle.dump(lot, open(f"{args.sortie}.{k}.pkl", "wb"))
    pas = total["pas de la référence"]
    resume = {"trajectoires": n + 1, "comptes": dict(sorted(total.items())),
              "couverture des pas (dans le masque / pas de la référence) %": round(100 * total["dans le masque"] / max(1, pas), 3),
              "couverture hors pas sautés %": round(100 * total["dans le masque"] / max(1, pas - total["sautés (résultat vide ou erreur)"]), 3),
              "part recopiée de la phrase %": round(100 * total["caractères recopiés d'un nœud"] / max(1, total["caractères de phrase"]), 1),
              "duree_s": round(time.time() - t0), "base": str(args.base), "natures (monde B)": args.natures}
    Path(f"{args.sortie}.resume.json").write_text(json.dumps(resume, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(resume, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
