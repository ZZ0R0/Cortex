#!/usr/bin/env python3
"""Préparer les démonstrations, entraîner et mesurer le marcheur appris (PLAN-INTELLECT §2.4 : imitation, puis renforcement, puis
l'éditabilité).

    cd poc && ../.venv/bin/python intellect/entrainer_marcheur.py --base data/takalaya/2wiki-marcheur.rkyv --jeu data/jeux/2wiki/dev.json --preparer
    cd poc && ../.venv/bin/python intellect/entrainer_marcheur.py --base … --jeu … --epoques 12 --epoques-renforcement 6
    cd poc && ../.venv/bin/python intellect/entrainer_marcheur.py --base … --jeu … --editabilite 20

À quoi ça sert : répondre à la question du §2.4 — le cortex peut-il apprendre à parcourir takalaya, sans chemin écrit à la main, et faire
aussi bien que le programme à la main (`compose.py`, 25,3 % sur 2Wiki) ? Trois mesures, sur les questions de test (20 %, par crc32 du
texte de la question, les mêmes que `entrainer_politique.py`) :
1. **la borne** : la part des questions pour lesquelles un chemin de l'entité à la réponse existe dans la base (≤ H pas, sorties coupées
   à K) — le marcheur ne peut pas faire mieux ; la distribution des longueurs, les chemins de rôles les plus fréquents par type ;
2. **le marcheur de bout en bout** : il part de l'entité, marche seul, s'arrête ; sa réponse exacte (`compose.meme_reponse`) par type,
   contre compose sur les mêmes questions ; les échecs par cause (entité absente / pas de chemin dans la base / le chemin passe hors des
   K sorties / mauvais pas / arrêt trop tôt / arrêt trop tard / décision fausse) ;
3. **l'éditabilité** : 20 questions justes, le fait final changé en mémoire (`replace` à 0 + `accumulate`, ou `compound` à un compte
   supérieur : les mêmes gestes que `mesures/editabilite.py`), le marcheur rejoué : combien de réponses suivent le nouveau fait.

Ce qu'il fait : `--preparer` résout les entités et cherche les plus courts chemins (8 processus, écrit `<jeu>.marcheur.demos.jsonl`) ;
l'entraînement lit ce fichier, encode les pas des démonstrations (`marcheur.exemples_de_demonstration`), apprend par imitation
(moins le log de la probabilité totale des bonnes sorties), puis par renforcement (REINFORCE : des marches tirées au sort, récompense 1 si
le texte d'arrêt est la réponse, 0 sinon, moins 0,02 par pas, ligne de base = la moyenne mobile ; la perte d'imitation reste mêlée pour
tenir) ; écrit `<jeu>.marcheur.pt` et `<jeu>.marcheur.json`.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import torch

RACINE_POC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE_POC))

from intellect.compose import meme_reponse  # noqa: E402
from intellect.marcheur import (CASE_REPONDRE, FINALES, H, K, PARENTHESE_FINALE, But, Candidat, Demonstration, Depart, Encodeur, Etat, Graphe,  # noqa: E402
                                Marcheur, ReseauMarcheur, Sortie, au_test, chaine_de_la_question, charger, demo_guidee, exemples_de_demonstration,
                                finale_attendue, lots,
                                Tenseurs, nom_de_sortie, partage, perte_cases_justes, plus_courts_chemins, profil_par_question,
                                profil_remettre, sous_buts)
import copy  # noqa: E402

COUT_PAS = 0.02
_GRAPHE_RECOMPENSE: list = []   # le graphe courant, pour que la récompense du renforcement compte les alias
LONGUEUR_DEMO = 2        # les démonstrations d'imitation : les chemins d'au plus 2 pas (les plus longs sont des coïncidences par des hubs)
LONGUEUR_MAX = LONGUEUR_DEMO   # la longueur admise d'une démonstration : 2 (plus courts chemins) ou H (guidées par les preuves) ; fixée par main
DEUX_ENTITES = ("comparison", "bridge_comparison")

# ───────────────────────────── 1. les démonstrations, en parallèle ─────────────────────────────

_TRAVAIL: dict = {}


def _initialiser(chemin_base: str, mode: str = "plat", sauts: bool = False, depart: str = "titres", demos: str = "courtes", alias_gratuit: bool = True) -> None:
    import takalaya
    # `Archive.open` (second audit d'optimisation §1.6) : lecture seule, par mmap, sans copier la base en mémoire.
    base = takalaya.Archive.open(chemin_base)
    _TRAVAIL["graphe"] = Graphe(base, mode=mode, sauts=sauts, alias_gratuit=alias_gratuit)
    _TRAVAIL["depart"] = Depart(base, depart)
    _TRAVAIL["demos"] = demos


def demo_en_dict(d: Demonstration | None) -> dict | None:
    return None if d is None else {"longueur": d.longueur, "chemins": d.chemins, "bons": {str(n): v for n, v in d.bons.items()},
                                   "buts": sorted(d.buts), "developpes": d.developpes, "par_saut": d.par_saut}


def demo_de_dict(d: dict | None, depart: int) -> Demonstration | None:
    return None if d is None else Demonstration(depart, d["longueur"], {int(n): v for n, v in d["bons"].items()}, set(d["buts"]),
                                                [[tuple(x) for x in c] for c in d["chemins"]], d.get("developpes", 0), d.get("par_saut", False))


def preparer_question(q: dict) -> dict:
    """Une question → ses entités, ses démonstrations (une par entité : vers la réponse, ou vers le sous-but des preuves pour deux
    entités), si le chemin existe seulement au-delà des K sorties, et l'action finale attendue."""
    g, depart = _TRAVAIL["graphe"], _TRAVAIL["depart"]
    guidees = _TRAVAIL.get("demos", "courtes") == "guidees"
    entites = depart.entites(q["question"], q.get("context"))
    deux = q["type"] in DEUX_ENTITES
    buts = sous_buts(q, entites) if deux else [q["answer"]]
    demos, hors_k, par_preuves = [], [], []
    for (texte, e), but in zip(entites[:2] if deux else entites[:1], buts):
        if e is None or not but:
            demos.append(None)
            hors_k.append(False)
            par_preuves.append(False)
            continue
        b = But(g, but)
        d = None
        if guidees:
            # la démonstration guidée par la chaîne de preuves (un bond = un fait nommé par la question) ; pour une entité seule, la chaîne
            # doit finir sur la réponse (sinon elle décrit autre chose) ; pour deux entités, elle finit sur le sous-but
            chaine = chaine_de_la_question(q, texte, deux)
            if chaine:
                d = demo_guidee(g, e, chaine)
        par_preuves.append(d is not None)
        if d is None:
            # le repli : le plus court chemin vers le but, borné à LONGUEUR_DEMO pas (au-delà, des coïncidences par des hubs, §7.4) ; en mode
            # guidé, ces démonstrations de repli ne servent qu'à la borne et aux causes d'échec, pas à l'imitation (`seulement_guidees`)
            d = plus_courts_chemins(g, e, b, h=LONGUEUR_DEMO, sorties_fn=g.sorties_directes)
        if g.sauts and (d is None or d.longueur > LONGUEUR_DEMO):
            # un chemin par `closest` / `step` n'est admis que s'il n'existe aucun chemin ≤ 2 par les sorties directes
            d_saut = plus_courts_chemins(g, e, b, h=LONGUEUR_DEMO, sorties_fn=g.sorties)
            if d_saut is not None:
                d = d_saut
        demos.append(demo_en_dict(d))
        # « hors des K » : un chemin de ≤ 2 pas existe avec toutes les sorties mais pas avec les K premières (au-delà de 2 pas, les
        # chemins passent par des hubs — « film », « united states » — et sont des coïncidences, voir §7.4)
        hors_k.append((d is None or d.longueur > LONGUEUR_DEMO)
                      and plus_courts_chemins(g, e, b, h=LONGUEUR_DEMO, toutes=True, budget=2_000_000) is not None)
    return {"question": q["question"], "type": q["type"], "answer": q["answer"], "entites": entites, "buts": buts, "demos": demos,
            "hors_k": hors_k, "par_preuves": par_preuves, "finale": finale_attendue(q, entites) if deux else None,
            "roles": [None if d is None else demo_de_dict(d, e).roles(g) for d, (_, e) in zip(demos, entites)]}


def preparer(chemin_base: Path, questions: list[dict], sortie: Path, processus: int = 6, mode: str = "plat", sauts: bool = False,
             depart: str = "titres", demos: str = "courtes", alias_gratuit: bool = True) -> list[dict]:
    import multiprocessing as mp
    t0 = time.time()
    ctx = mp.get_context("spawn")
    with ctx.Pool(processus, initializer=_initialiser, initargs=(str(chemin_base), mode, sauts, depart, demos, alias_gratuit)) as pool, open(sortie, "w", encoding="utf-8") as f:
        prepares = []
        for n, p in enumerate(pool.imap(preparer_question, questions, chunksize=16)):
            prepares.append(p)
            f.write(json.dumps(p, ensure_ascii=False) + "\n")
            if (n + 1) % 1000 == 0:
                print(f"  {n + 1:,} questions préparées · {time.time() - t0:.0f} s", flush=True)
    print(f"{len(prepares):,} questions préparées en {time.time() - t0:.0f} s → {sortie}")
    return prepares


def mesurer_borne(prepares: list[dict], seulement_test: bool = False) -> dict:
    """La borne du marcheur : la part des questions où toutes les entités sont résolues ET chaque marche a un chemin (≤ H, K sorties) ET
    (deux entités) l'action finale attendue existe ; par type, avec les longueurs et les chemins de rôles les plus fréquents."""
    par_type: dict[str, Counter] = defaultdict(Counter)
    longueurs: dict[str, Counter] = defaultdict(Counter)
    roles: dict[str, Counter] = defaultdict(Counter)
    for p in prepares:
        if seulement_test and not au_test(p["question"]):
            continue
        t = p["type"]
        c = par_type[t]
        c["total"] += 1
        n_att = 2 if t in DEUX_ENTITES else 1
        ents = p["entites"][:n_att]
        if len(ents) < n_att or any(e is None for _, e in ents):
            c["entite_absente"] += 1
            continue
        if t in DEUX_ENTITES and p["finale"] is None:
            c["finale_impossible"] += 1
            continue
        if all(d is not None for d in p["demos"][:n_att]):
            c["chemin_4"] += 1
            lg = max(d["longueur"] for d in p["demos"][:n_att])
            longueurs[t][lg] += 1
            if any(d.get("par_saut") for d in p["demos"][:n_att]):
                c["chemin_saut"] += 1                       # gagné par closest / step (aucun chemin direct ≤ 2)
            if lg <= LONGUEUR_MAX:
                c["chemin_2"] += 1
                roles[t][" ‖ ".join(r or "" for r in p["roles"][:n_att])] += 1
                if all(p.get("par_preuves", [False] * n_att)[:n_att]):
                    c["guidees"] += 1
            elif any(h for h in p["hors_k"]):
                c["hors_k"] += 1
        elif any(h for h in p["hors_k"]):
            c["hors_k"] += 1
        else:
            c["sans_chemin"] += 1
    total = sum(c["total"] for c in par_type.values())
    return {"questions": total, "borne_2": round(sum(c["chemin_2"] for c in par_type.values()) / max(1, total), 4),
            "chemin_saut": sum(c["chemin_saut"] for c in par_type.values()),
            "borne_4": round(sum(c["chemin_4"] for c in par_type.values()) / max(1, total), 4),
            "par_type": {t: {**c, "borne_2": round(c["chemin_2"] / c["total"], 4), "borne_4": round(c["chemin_4"] / c["total"], 4),
                             "longueurs": dict(sorted(longueurs[t].items())), "chemins_frequents": roles[t].most_common(8)}
                         for t, c in par_type.items()}}


# ───────────────────────────── 2. les exemples d'imitation ─────────────────────────────

def exemples_imitation(enc: Encodeur, prepares: list[dict], longueur_max: int | None = None, seulement_guidees: bool = False) -> list:
    """Tous les pas des démonstrations des questions d'apprentissage (chemins de longueur ≤ `longueur_max` : au-delà, trop de
    coïncidences — une année de mort atteinte par le conjoint d'un conjoint), plus le pas de décision pour deux entités (quand les deux
    marches ont une démonstration). `seulement_guidees` : les démonstrations guidées par les preuves seulement (pas les replis)."""
    longueur_max = LONGUEUR_MAX if longueur_max is None else longueur_max
    out = []
    for p in prepares:
        deux = p["type"] in DEUX_ENTITES
        n_att = 2 if deux else 1
        ents = p["entites"][:n_att]
        if len(ents) < n_att or any(e is None for _, e in ents):
            continue
        demos = [demo_de_dict(d, e) for d, (_, e) in zip(p["demos"][:n_att], ents)]
        demos = [None if (d is None or d.longueur > longueur_max or d.longueur == 0) else d for d in demos]
        if seulement_guidees:
            guidees = p.get("par_preuves", [False] * n_att)
            demos = [d if (i < len(guidees) and guidees[i]) else None for i, d in enumerate(demos)]
        for k, (d, (_, e)) in enumerate(zip(demos, ents)):
            if d is not None:
                out += exemples_de_demonstration(enc, p["question"], d, k=(k + 1) if deux else 0, n_entites=n_att)
        if deux and p["finale"] and all(d is not None for d in demos):
            fins = (sorted(demos[0].buts)[0], sorted(demos[1].buts)[0])
            out.append(enc.encoder(Etat(p["question"], ents[0][1], ents[0][1], [], k=0, n_entites=2, decision=True, fins=fins),
                                   bons_finaux={p["finale"]}))
    return out


# ───────────────────────────── 3. l'évaluation de bout en bout ─────────────────────────────

def cause_de_l_echec(g: Graphe, p: dict, r) -> str:
    """Pourquoi le marcheur a répondu faux : la base (pas de chemin), la coupure (hors des K), ou lui (mauvais pas, arrêt trop tôt,
    arrêt trop tard, décision fausse), en comparant sa marche au graphe des plus courts chemins."""
    deux = p["type"] in DEUX_ENTITES
    n_att = 2 if deux else 1
    if r.raison == "entité absente":
        return "entité absente"
    if deux and p["finale"] is None:
        return "réponse hors formulation (ni oui/non ni une entité)"
    demos = [demo_de_dict(d, e) for d, (_, e) in zip(p["demos"][:n_att], p["entites"][:n_att])]
    if any(d is None for d in demos):
        return "sortie hors des K" if any(p["hors_k"]) else "pas de chemin dans la base"
    if any(d.longueur > LONGUEUR_MAX for d in demos):
        return "sortie hors des K" if any(p["hors_k"]) else f"pas de chemin court (≤ {LONGUEUR_MAX}) dans la base"
    causes = []
    for m, d in zip(r.marches, demos):
        if m.arret is not None and m.arret in d.buts:
            continue
        cause = "mauvais pas"
        for n, s in zip(m.noeuds, m.sorties + [None]):
            if n in d.buts:
                cause = "arrêt trop tard"
                break
            bons = d.bons.get(n)
            if bons is None:
                break                                   # déjà sorti du graphe des plus courts chemins
            if s is None:
                cause = "arrêt trop tôt"
                break
            if g.sorties(n).index(s) not in bons if s in g.sorties(n) else True:
                break
        if m.arret is None:
            cause = "arrêt trop tard"
        causes.append(cause)
    if causes:
        return causes[0]
    return "décision fausse" if deux else "mauvais pas"


def evaluer(marcheur: Marcheur, prepares: list[dict], compose_justes: dict[str, bool] | None, lot: int = 512,
            detail: Path | None = None, entites_par_question: dict[str, list] | None = None) -> dict:
    """Le marcheur de bout en bout sur des questions : réponses exactes par type, contre compose sur les mêmes questions, la borne, et
    les échecs par cause. `entites_par_question` : un autre départ (la question seule) à la place des entités des démonstrations."""
    g = marcheur.g
    par_type: dict[str, Counter] = defaultdict(Counter)
    causes: dict[str, Counter] = defaultdict(Counter)
    f = open(detail, "w", encoding="utf-8") if detail else None
    marcheur.reseau.eval()
    relations_vues = cibles_vues = pas_total = 0
    with torch.no_grad():
        for i in range(0, len(prepares), lot):
            morceau = prepares[i:i + lot]
            def ents(p):
                return entites_par_question.get(p["question"], []) if entites_par_question is not None else p["entites"]
            reponses = marcheur.repondre_lot([(p["question"], None, ents(p)) for p in morceau])
            for p, r in zip(morceau, reponses):
                for m in r.marches:
                    relations_vues += m.relations_vues
                    cibles_vues += m.cibles_vues
                    pas_total += len(m.sorties) + (1 if m.arret is not None else 0)
                t = p["type"]
                c = par_type[t]
                c["total"] += 1
                juste = juste_avec_alias(g, r, p["answer"])
                c["justes"] += juste
                c["justes_strictes"] += r.texte is not None and meme_reponse(r.texte, p["answer"])   # sans les alias du nœud d'arrêt
                # « fondée » : juste ET chaque marche arrêtée sur un nœud qui est le but de sa démonstration (pour deux entités, tirer
                # l'entité au sort donne déjà 50 % : seule la réponse fondée compte comme une marche réussie)
                n_att_ = 2 if t in DEUX_ENTITES else 1
                demos_ = [demo_de_dict(d, e) for d, (_, e) in zip(p["demos"][:n_att_], p["entites"][:n_att_])]
                fondee = juste and len(r.marches) == n_att_ and all(d is not None and m.arret is not None and m.arret in d.buts
                                                                     for m, d in zip(r.marches, demos_))
                c["fondees"] += fondee
                if r.texte is None:
                    c["refus"] += 1
                    n_a = 2 if t in DEUX_ENTITES else 1
                    if any(d is None for d in p["demos"][:n_a]) or len(p["entites"]) < n_a or any(e is None for _, e in p["entites"][:n_a]):
                        c["refus_justifies"] += 1               # refusé ET la base n'avait pas le chemin (ou l'entité) : le bon refus
                else:
                    c["repondus"] += 1
                    c["repondus_justes"] += juste
                if compose_justes is not None:
                    cj = compose_justes.get(p["question"], False)
                    c["compose"] += cj
                    c["compose_seul"] += cj and not juste
                    c["marcheur_seul"] += juste and not cj
                n_att = 2 if t in DEUX_ENTITES else 1
                c["borne"] += (all(d is not None and d["longueur"] <= LONGUEUR_MAX for d in p["demos"][:n_att]) and len(p["entites"]) >= n_att
                               and (t not in DEUX_ENTITES or p["finale"] is not None))
                if not juste:
                    if entites_par_question is not None and [e for _, e in ents(p)][:n_att_] != [e for _, e in p["entites"]][:n_att_]:
                        causes[t]["entité différente du titre (départ sur la question)"] += 1
                    else:
                        causes[t][cause_de_l_echec(g, p, r)] += 1
                if f:
                    f.write(json.dumps({"question": p["question"], "type": t, "attendu": p["answer"], "reponse": r.texte, "juste": juste,
                                        "marche": marcheur.lire(r)}, ensure_ascii=False) + "\n")
    if f:
        f.close()
    total = sum(c["total"] for c in par_type.values())
    justes = sum(c["justes"] for c in par_type.values())
    out = {"questions": total, "marcheur": round(justes / max(1, total), 4),
           "marcheur_strict": round(sum(c["justes_strictes"] for c in par_type.values()) / max(1, total), 4),
           "fondees": round(sum(c["fondees"] for c in par_type.values()) / max(1, total), 4),
           "compose": round(sum(c["compose"] for c in par_type.values()) / max(1, total), 4),
           "borne": round(sum(c["borne"] for c in par_type.values()) / max(1, total), 4),
           "refus": sum(c["refus"] for c in par_type.values()),
           "refus_justifies": sum(c["refus_justifies"] for c in par_type.values()),
           "repondus": sum(c["repondus"] for c in par_type.values()),
           "precision_repondu": round(sum(c["repondus_justes"] for c in par_type.values()) / max(1, sum(c["repondus"] for c in par_type.values())), 4),
           "relations_par_pas": round(relations_vues / max(1, pas_total), 2), "cibles_par_second_niveau": round(cibles_vues / max(1, pas_total), 2),
           "par_type": {t: {**c, "marcheur": round(c["justes"] / c["total"], 4), "fondees_taux": round(c["fondees"] / c["total"], 4),
                            "compose_taux": round(c["compose"] / c["total"], 4),
                            "borne_taux": round(c["borne"] / c["total"], 4), "causes": dict(causes[t].most_common())}
                        for t, c in par_type.items()},
           "causes": dict(sum(causes.values(), Counter()).most_common())}
    return out


def valider(marcheur: Marcheur, validation: list[dict]) -> dict:
    """La validation pendant l'entraînement, en marche gloutonne et sans refus (le faisceau coûte 30× plus et ne sert qu'à la fin :
    vérificateur, seuil, test)."""
    faisceau, seuil = marcheur.faisceau, marcheur.seuil
    marcheur.faisceau, marcheur.seuil = 1, 0.0
    try:
        return evaluer(marcheur, validation, None)
    finally:
        marcheur.faisceau, marcheur.seuil = faisceau, seuil


def charger_compose(chemin: Path | None) -> dict[str, bool] | None:
    """question → compose a-t-il répondu juste (le `.jsonl` de `compose.py --jeu`)."""
    if chemin is None or not chemin.exists():
        return None
    out = {}
    with open(chemin, encoding="utf-8") as f:
        for ligne in f:
            d = json.loads(ligne)
            out[d["question"]] = bool(d.get("juste"))
    return out


# ───────────────────────────── 4. le renforcement ─────────────────────────────

def juste_avec_alias(g: Graphe, r, attendu: str) -> bool:
    """La réponse est juste si le texte rendu l'est, ou — une entité à une marche — si le texte d'un alias du nœud d'arrêt l'est
    (« irish » pour « Ireland » quand `ireland →alias→ irish`) : un alias ne coûte pas un pas."""
    if r.texte is not None and meme_reponse(r.texte, attendu):
        return True
    if len(r.marches) == 1 and r.marches[0].arret is not None:
        return any(meme_reponse(t, attendu) for t in g.textes(r.marches[0].arret))
    return False


COUT_FAUX = 0.5          # une réponse fausse coûte plus qu'un refus : +1 juste, 0 pas de réponse, −0,5 faux (le refus devient rationnel)


def recompense(p: dict, r) -> float:
    juste = juste_avec_alias(_GRAPHE_RECOMPENSE[0], r, p["answer"]) if _GRAPHE_RECOMPENSE else (r.texte is not None and meme_reponse(r.texte, p["answer"]))
    pas = sum(len(m.sorties) for m in r.marches)
    valeur = 1.0 if juste else (0.0 if r.texte is None else -COUT_FAUX)
    return valeur - COUT_PAS * pas


def epoque_renforcement(marcheur: Marcheur, optimiseur, prepares_train: list[dict], exemples_imitation_, lot: int, appareil: str,
                        ligne_de_base: list[float], melange: float = 0.5, tenseurs: Tenseurs | None = None) -> dict:
    """Une époque de REINFORCE : des marches tirées au sort sur les questions d'apprentissage, la récompense (1 si le texte d'arrêt est la
    réponse, 0 sinon, −0,02 par pas), la perte −Σ (R − b)·log p ; un lot d'imitation est ajouté à chaque pas (`melange`) pour que la
    politique ne s'effondre pas sur « répondre ici »."""
    marcheur.reseau.train()
    random.shuffle(prepares_train)
    total_r, n, total_perte = 0.0, 0, 0.0
    for i in range(0, len(prepares_train), lot):
        morceau = [p for p in prepares_train[i:i + lot] if p["entites"] and p["entites"][0][1] is not None]
        if not morceau:
            continue
        reponses = marcheur.repondre_lot([(p["question"], None, p["entites"]) for p in morceau], echantillonner=True)
        recompenses = [recompense(p, r) for p, r in zip(morceau, reponses)]
        b = float(np.mean(ligne_de_base[-50:])) if ligne_de_base else 0.0
        pertes = []
        for r, R in zip(reponses, recompenses):
            if r.log_probs:
                pertes.append(-(R - b) * torch.stack(r.log_probs).sum())
        if not pertes:
            continue
        perte = torch.stack(pertes).mean()
        if melange > 0 and (tenseurs is not None or exemples_imitation_):
            if tenseurs is not None:
                t = tenseurs.lot_aleatoire(lot)
            else:
                im = random.sample(exemples_imitation_, min(lot, len(exemples_imitation_)))
                t = next(lots(im, len(im), appareil))
            perte = perte + melange * perte_cases_justes(marcheur.reseau(*t[:8]), t[8])
        optimiseur.zero_grad()
        perte.backward()
        torch.nn.utils.clip_grad_norm_(marcheur.reseau.parameters(), 1.0)
        optimiseur.step()
        ligne_de_base.append(float(np.mean(recompenses)))
        total_r += sum(recompenses)
        n += len(recompenses)
        total_perte += float(perte) * len(recompenses)
    return {"recompense_moyenne": round(total_r / max(1, n), 4), "perte": round(total_perte / max(1, n), 4)}


# ───────────────────────────── 4bis. le vérificateur et le refus ─────────────────────────────

def candidats_etiquetes(marcheur: Marcheur, prepares: list[dict]) -> list[tuple[Etat, list[Candidat], list[bool]]]:
    """Les candidats du faisceau par marche, sur des questions dont la réponse est connue, étiquetés juste / faux : (état de départ,
    candidats, étiquettes). Une entité : le texte de l'arrêt ou d'un alias est la réponse ; deux entités : l'arrêt est le sous-but de la
    marche, lu dans les preuves. Une marche sans aucun candidat juste est un exemple de « aucun »."""
    g = marcheur.g
    out: list[tuple[Etat, list[Candidat], list[bool]]] = []
    for i in range(0, len(prepares), 256):
        morceau = [p for p in prepares[i:i + 256] if p["entites"] and p["entites"][0][1] is not None]
        departs, infos = [], []
        for qi, p in enumerate(morceau):
            deux = p["type"] in DEUX_ENTITES
            ids = [e for _, e in p["entites"] if e is not None][:2]
            if deux and len(ids) < 2:
                continue
            for k, e in enumerate(ids if deux else ids[:1]):
                departs.append((qi * 2 + k, Etat(p["question"], e, e, [], k=(k + 1) if deux else 0, n_entites=2 if deux else 1)))
                infos.append((qi * 2 + k, p, k))
        with torch.no_grad():
            candidats = marcheur.marcher_faisceau(departs)
        etats = dict(departs)
        for cle, p, k in infos:
            liste = candidats.get(cle, [])
            if not liste:
                continue
            deux = p["type"] in DEUX_ENTITES
            but = But(g, p["buts"][k]) if deux and p["buts"][k] else None
            etiquettes = [bool(but is not None and but(c.arret)) if deux else any(meme_reponse(t, p["answer"]) for t in g.textes(c.arret)) for c in liste]
            out.append((etats[cle], liste, etiquettes))
    return out


def entrainer_verificateur(marcheur: Marcheur, prepares_train: list[dict], epoques: int = 2, lot: int = 64, lr: float = 3e-4) -> dict:
    """Entraîne le vérificateur (la tête `verif` et le logit « aucun », le reste gelé) par classement : pour chaque marche, un softmax sur
    ses candidats et « aucun », et la perte est moins le log de la probabilité totale des bonnes options (les candidats justes, ou « aucun »
    s'il n'y en a pas). C'est un apprentissage par contraste — il voit les mauvais chemins, que l'imitation ne montre jamais — et il
    apprend en même temps quand refuser. `lot` = marches par lot."""
    marcheur.reseau.eval()
    t0 = time.time()
    groupes = candidats_etiquetes(marcheur, prepares_train)
    duree_candidats = time.time() - t0
    if not groupes:
        return {"candidats": 0}
    n_candidats = sum(len(l) for _, l, _ in groupes)
    positifs = sum(sum(e) for _, _, e in groupes)
    sans_juste = sum(1 for _, _, e in groupes if not any(e))
    parametres = list(marcheur.reseau.verif.parameters()) + [marcheur.reseau.verif_aucun]
    optimiseur = torch.optim.AdamW(parametres, lr=lr, weight_decay=0.01)
    perte_totale = 0.0
    for _ in range(epoques):
        random.shuffle(groupes)
        for i in range(0, len(groupes), lot):
            morceau = groupes[i:i + lot]
            candidats = {k: liste for k, (_, liste, _) in enumerate(morceau)}
            etats = {k: etat for k, (etat, _, _) in enumerate(morceau)}
            logits = marcheur.logits_candidats(candidats, etats)          # le tronc est gelé (pas d'optimiseur dessus) mais le graphe passe
            pertes = []
            for k, (_, _, etiquettes) in enumerate(morceau):
                lg = torch.cat([logits[k], marcheur.reseau.verif_aucun])
                bons = torch.tensor(etiquettes + [not any(etiquettes)], device=lg.device)
                pertes.append(torch.logsumexp(lg, 0) - torch.logsumexp(lg.masked_fill(~bons, -1e9), 0))
            perte = torch.stack(pertes).mean()
            optimiseur.zero_grad()
            perte.backward()
            optimiseur.step()
            perte_totale = float(perte)
    marcheur.reseau.verif_entraine = True
    marcheur.reseau.eval()
    return {"candidats": n_candidats, "positifs": int(positifs), "marches": len(groupes), "marches_sans_juste": sans_juste,
            "perte": round(perte_totale, 4), "duree_candidats_s": round(duree_candidats)}


def choisir_seuil(marcheur: Marcheur, validation: list[dict]) -> tuple[float, list[dict]]:
    """Le seuil de refus, calé sur la validation : pour chaque seuil candidat, le gain = justes − COUT_FAUX × faux parmi les réponses
    données (la même valeur que la récompense) ; rend le meilleur seuil et la courbe (seuil, répondus, précision, exact)."""
    g = marcheur.g
    ancien = marcheur.seuil
    marcheur.seuil = 0.0
    lignes = []
    with torch.no_grad():
        for i in range(0, len(validation), 512):
            morceau = validation[i:i + 512]
            for p, r in zip(morceau, marcheur.repondre_lot([(p["question"], None, p["entites"]) for p in morceau])):
                lignes.append((r.confiance if not r.raison else -1.0, juste_avec_alias(g, r, p["answer"]), r.texte is not None))
    marcheur.seuil = ancien
    courbe, meilleur = [], (0.0, -1e9)
    for seuil in [0.0] + [x / 20 for x in range(1, 20)]:
        justes = sum(1 for c, j, t in lignes if t and c >= seuil and j)
        faux = sum(1 for c, j, t in lignes if t and c >= seuil and not j)
        repondus = justes + faux
        gain = justes - COUT_FAUX * faux
        courbe.append({"seuil": seuil, "repondus": repondus, "precision": round(justes / repondus, 4) if repondus else 0.0,
                       "exact": round(justes / max(1, len(lignes)), 4), "gain": gain})
        if gain > meilleur[1]:
            meilleur = (seuil, gain)
    return meilleur[0], courbe


# ───────────────────────────── 5. l'éditabilité ─────────────────────────────

def editabilite(marcheur: Marcheur, prepares_test: list[dict], nombre: int = 20) -> dict:
    """Prend `nombre` questions à une entité répondues juste, change le fait final dans la base en mémoire, refait marcher.

    Le fait final : la dernière sortie de la marche. Un lien `source →rôle→ cible` : `replace(source, rôle, cible, 0)` puis
    `accumulate(source, rôle, nouvelle, 1)`. Un événement : `set_compound_count(ancien, 0)` (il ne pèse plus rien, il n'est plus une
    sortie) puis `compound(tête, parties avec la partie remplacée, compte de l'ancien)`. La nouvelle cible : pour une date, la même + 10 ans (une quantité créée
    par `quantity`) ; pour une notion, la réponse d'une autre question du même rôle (un autre lieu, une autre personne). Suit = le
    marcheur répond maintenant le texte de la nouvelle cible. Chaque modification est défaite avant la suivante.
    """
    g = marcheur.g
    b = g.base
    unite_date = b.id("date")
    reservoir: dict[int, list[int]] = defaultdict(list)       # rôle → cibles vues (pour choisir une autre notion existante)
    justes = []
    with torch.no_grad():
        for i in range(0, len(prepares_test), 512):
            morceau = [p for p in prepares_test[i:i + 512] if p["type"] not in DEUX_ENTITES]
            if not morceau:
                continue
            for p, r in zip(morceau, marcheur.repondre_lot([(p["question"], None, p["entites"]) for p in morceau])):
                if juste_avec_alias(g, r, p["answer"]) and r.marches and r.marches[0].sorties:
                    justes.append((p, r))
                    s = r.marches[0].sorties[-1]
                    reservoir[s.role].append(s.cible)
    resultats = {"total": 0, "suivent": 0, "restent": 0, "autres": 0, "exemples": []}
    for p, r in justes[: nombre * 3]:
        if resultats["total"] >= nombre:
            break
        m = r.marches[0]
        s: Sortie = m.sorties[-1]
        source = m.noeuds[-2]
        if g.est_date(s.cible):
            v = g.valeur(s.cible)
            nouveau = b.quantity(unite_date, b.number(f"{int(v) + 100000:08d}"), None)
        else:
            autres = [c for c in reservoir[s.role] if c != s.cible]
            if not autres:
                continue
            nouveau = autres[0]
        inverses = []
        if s.genre == "lien":
            compte = b.weight(source, s.role, s.cible) or 0
            b.replace(source, s.role, s.cible, 0)
            compte_nouveau = b.weight(source, s.role, nouveau) or 0
            b.accumulate(source, s.role, nouveau, 1)
            inverses = [(b.replace, (source, s.role, s.cible, compte)), (b.replace, (source, s.role, nouveau, compte_nouveau))]
        else:
            parties = b.parts(s.evenement)
            tete = b.head(s.evenement)
            parties_nouvelles = [(ro, nouveau if (ro == s.role and pa == s.cible) else pa) for ro, pa in parties]
            compte = b.compound_count(s.evenement) or 1
            b.set_compound_count(s.evenement, 0)
            ev_nouveau, _ = b.compound(tete, parties_nouvelles, compte)
            compte_avant = (b.compound_count(ev_nouveau) or 0) - compte          # ce que le nouvel événement pesait déjà (0 s'il est créé)
            inverses = [(b.set_compound_count, (s.evenement, compte)), (b.set_compound_count, (ev_nouveau, compte_avant))]
        for n in (source, nouveau, s.cible):
            g.oublier(n)
            marcheur.enc.oublier(n)
        with torch.no_grad():
            r2 = marcheur.repondre_lot([(p["question"], None, p["entites"])])[0]
        attendu = g.texte(nouveau)
        resultats["total"] += 1
        if r2.texte is not None and attendu is not None and meme_reponse(r2.texte, attendu):
            cas = "suivent"
        elif juste_avec_alias(g, r2, p["answer"]):
            cas = "restent"
        else:
            cas = "autres"
        resultats[cas] += 1
        if len(resultats["exemples"]) < nombre:
            resultats["exemples"].append({"question": p["question"], "avant": r.texte, "nouveau": attendu, "apres": r2.texte, "cas": cas,
                                          "fait": f"{s.genre} {g.texte(source)} {nom_de_sortie(g, s)} {g.texte(s.cible)}"})
        for fonction, arguments in inverses:
            fonction(*arguments)
        for n in (source, nouveau, s.cible):
            g.oublier(n)
            marcheur.enc.oublier(n)
    return resultats


# ───────────────────────────── main ─────────────────────────────

def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--base", type=Path, required=True)
    p.add_argument("--jeu", type=Path, required=True)
    p.add_argument("--compose", type=Path, default=None, help="le .jsonl de compose.py sur le même jeu (défaut : <jeu>.compose.<base>.jsonl)")
    p.add_argument("--preparer", action="store_true", help="(re)calcule les démonstrations")
    p.add_argument("--preparer-seulement", action="store_true", help="prépare les démonstrations (du jeu et des jeux d'entraînement), imprime la borne, et s'arrête")
    p.add_argument("--processus", type=int, default=8)
    p.add_argument("--epoques", type=int, default=0, help="0 : jusqu'au plateau de validation (--patience) ; sinon un nombre fixe")
    p.add_argument("--epoques-renforcement", type=int, default=6)
    p.add_argument("--lot", type=int, default=128)
    p.add_argument("--limite", type=int, default=None)
    p.add_argument("--editabilite", type=int, default=20)
    p.add_argument("--jeux-entrainement", type=Path, nargs="*", default=[], help="d'autres jeux (train.json de 2Wiki) dont les questions servent à l'entraînement seulement")
    p.add_argument("--limite-entrainement", type=int, default=None, help="au plus N questions prises dans chaque jeu supplémentaire")
    p.add_argument("--patience", type=int, default=5, help="arrêt quand les fondées de validation n'ont pas monté depuis N époques (avec --epoques 0 : illimité)")
    p.add_argument("--lr", type=float, default=3e-4)
    p.add_argument("--lot-renforcement", type=int, default=96, help="questions par lot de REINFORCE (le graphe de toutes les marches du lot est gardé : 256 faisait déborder la carte)")
    p.add_argument("--d", type=int, default=256)
    p.add_argument("--couches", type=int, default=2)
    p.add_argument("--modele", type=Path, default=None, help="un .pt sauvé : rejoue l'évaluation et l'éditabilité sans réentraîner (avec --epoques 0)")
    p.add_argument("--mode", choices=["plat", "relations"], default="plat", help="plat : K sorties confondues ; relations : la relation puis la cible (matching à deux niveaux)")
    p.add_argument("--sauts", action="store_true", help="ajoute les actions closest et step (≤ 8 cibles chacune)")
    p.add_argument("--decision", choices=["compose", "apprise"], default="compose", help="les traits du pas de décision : meme_pays (compose) ou alias / même id / plongements (apprise)")
    p.add_argument("--depart", choices=["titres", "question"], default="titres", help="l'évaluation finale avec les entités des titres du contexte, ou de la question seule (intellect/depart.py)")
    p.add_argument("--demos", choices=["guidees", "courtes"], default="guidees",
                   help="guidees : un plus court chemin par bond de la chaîne de preuves de 2Wiki (sans coïncidence) ; courtes : le plus court chemin vers la réponse (≤ 2 pas)")
    p.add_argument("--faisceau", type=int, default=1, help="B chemins gardés par marche (recherche en faisceau) ; 1 = la marche gloutonne")
    p.add_argument("--sans-alias-gratuit", action="store_true", help="n'offre pas les sorties des alias d'un nœud avec les siennes (mesure de l'alias gratuit)")
    p.add_argument("--epoques-verificateur", type=int, default=2, help="époques du vérificateur (avec --faisceau > 1) ; 0 = sans vérificateur (le plus probable gagne)")
    p.add_argument("--seuil", default="auto", help="le seuil de refus : auto (calé sur la validation, gain = justes − 0,5 × faux) ou un nombre ; 0 = jamais de refus")
    p.add_argument("--etiquette", default="")
    p.add_argument("--nom-run", default=None, help="le dossier TensorBoard (poc/data/journaux/marcheur/<nom>) ; défaut : l'étiquette ou la date")
    p.add_argument("--graine", type=int, default=0)
    args = p.parse_args(argv)
    t0 = time.time()
    torch.manual_seed(args.graine)
    random.seed(args.graine)
    suffixe = f"{args.base.stem}.{args.mode}{'.sauts' if args.sauts else ''}{'.guidees' if args.demos == 'guidees' else ''}{'' if args.sans_alias_gratuit else '.alias'}.d2"   # les démonstrations dépendent des sorties : avec l'alias gratuit, un autre cache ; « d2 » : la version des démonstrations (26 octobre : coupure à R_MAX qui garde les faits, démonstrations guidées réparées), un cache d'avant n'est pas relu
    global LONGUEUR_MAX
    LONGUEUR_MAX = H if args.demos == "guidees" else LONGUEUR_DEMO          # une démonstration guidée fait jusqu'à H pas (deux bonds de deux)

    def charger_prepares(jeu: Path, limite: int | None, forcer: bool) -> list[dict]:
        """Les démonstrations d'un jeu, depuis le cache `<jeu>.marcheur.demos.<base>.<mode>[.sauts].jsonl`, ou préparées (6 processus)."""
        chemin = Path(f"{jeu}.marcheur.demos.{suffixe}.jsonl")
        if forcer or not chemin.exists():
            qs = json.load(open(jeu, encoding="utf-8"))
            if limite:
                qs = qs[:limite]
            out = preparer(args.base, qs, chemin, args.processus, args.mode, args.sauts, demos=args.demos, alias_gratuit=not args.sans_alias_gratuit)
        else:
            out = [json.loads(l) for l in open(chemin, encoding="utf-8")]
            if limite:
                out = out[:limite]
        out = [p for p in out if p["type"] in DEUX_ENTITES or p["type"] in ("compositional", "inference")]
        for p_ in out:
            p_["entites"] = [tuple(e) for e in p_["entites"]]
        return out

    prepares = charger_prepares(args.jeu, args.limite, args.preparer)
    textes_dev = {p_["question"] for p_ in prepares}
    supplement: list[dict] = []
    for jeu in args.jeux_entrainement:
        sup = charger_prepares(jeu, args.limite_entrainement, args.preparer)
        supplement += [p_ for p_ in sup if p_["question"] not in textes_dev]      # jamais une question du dev (donc jamais du test)
    if supplement:
        print(f"{len(supplement):,} questions d'entraînement supplémentaires ({', '.join(j.name for j in args.jeux_entrainement)})")
    borne = mesurer_borne(prepares)
    if args.preparer_seulement:
        print(f"borne ≤ {LONGUEUR_DEMO} pas : {borne['borne_2']:.1%} sur {borne['questions']:,} questions du jeu ; {len(supplement):,} questions supplémentaires préparées")
        return
    guidees_total = sum(c.get("guidees", 0) for c in borne["par_type"].values())
    print(f"borne (un chemin existe, {K} sorties, mode {args.mode}{', sauts' if args.sauts else ''}, démos {args.demos}) : ≤ {LONGUEUR_MAX} pas {borne['borne_2']:.1%} · ≤ {H} pas {borne['borne_4']:.1%}"
          f" sur {borne['questions']:,} questions · par saut {borne['chemin_saut']} · guidées par les preuves {guidees_total:,}")
    for t, c in borne["par_type"].items():
        print(f"  {t:<18} ≤2 {c['borne_2']:.1%} · ≤4 {c['borne_4']:.1%}  longueurs {c['longueurs']}  entité absente {c.get('entite_absente', 0)}  hors K {c.get('hors_k', 0)}  sans chemin {c.get('sans_chemin', 0)}")
        for chemin, nb in c["chemins_frequents"][:4]:
            print(f"      {nb:>5}  {chemin}")
    base, graphe, enc, marcheur = charger(args.base, args.modele, mode=args.mode, sauts=args.sauts, decision=args.decision, d=args.d, couches=args.couches,
                                          faisceau=args.faisceau)
    if args.sans_alias_gratuit:
        graphe.alias_gratuit = False
    if args.modele is None:
        marcheur.faisceau = args.faisceau
    _GRAPHE_RECOMPENSE.append(graphe)
    appareil = marcheur.appareil
    carte = torch.cuda.get_device_name(0) if appareil == "cuda" else "cpu"
    # les trois parts : le test (exactement les questions de `au_test`), la validation (décide l'arrêt), l'entraînement (+ les jeux supplémentaires)
    train = [p_ for p_ in prepares if partage(p_["question"]) == "entrainement"] + supplement
    validation = [p_ for p_ in prepares if partage(p_["question"]) == "validation"]
    test = [p_ for p_ in prepares if au_test(p_["question"])]
    t1 = time.time()
    exemples = exemples_imitation(enc, train, seulement_guidees=(args.demos == "guidees"))
    import resource
    rss_go = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6
    print(f"{len(train):,} questions d'entraînement, {len(validation):,} de validation, {len(test):,} de test · {len(exemples):,} pas de démonstration"
          f" encodés en {time.time() - t1:.0f} s ({rss_go:.1f} Go de mémoire) · {carte}")
    compose_justes = charger_compose(args.compose or Path(f"{args.jeu}.compose.{args.base.stem}.jsonl"))
    print(f"réseau : {sum(x.numel() for x in marcheur.reseau.parameters()):,} paramètres (d = {args.d}, {args.couches} couches) · lot {args.lot} · lr {args.lr}")
    # le départ sur la question seule, pour le test (la mesure honnête, la seule rapportée) ; la validation garde les entités des démonstrations
    entites_q = None
    if args.depart == "question":
        try:
            depart_q = Depart(base, "question")
            t_q = time.time()
            entites_q = {p_["question"]: depart_q.entites(p_["question"]) for p_ in test}
            print(f"départ sur la question seule : {len(entites_q):,} questions de test résolues en {time.time() - t_q:.0f} s")
        except ImportError as erreur:
            print(f"départ sur la question seule : impossible, intellect/depart.py manque ({erreur}) ; départ par les titres")

    def test_final(detail: str | None = None) -> dict:
        return evaluer(marcheur, test, compose_justes, detail=Path(f"{args.jeu}.marcheur{args.etiquette}.{detail}.jsonl") if detail else None,
                       entites_par_question=entites_q)

    from torch.utils.tensorboard import SummaryWriter
    nom_run = args.nom_run or (args.etiquette.strip(".") or time.strftime("%Y%m%d-%H%M%S"))
    tb = SummaryWriter(log_dir=str(RACINE_POC / "data" / "journaux" / "marcheur" / nom_run))
    tb.add_text("reglages", json.dumps({k: str(v) for k, v in vars(args).items()}, ensure_ascii=False))
    if appareil == "cuda":
        torch.cuda.reset_peak_memory_stats()
    t_t = time.time()
    tenseurs = Tenseurs(exemples, appareil)                      # les exemples résidents sur la carte, une fois
    print(f"exemples empilés sur la carte en {time.time() - t_t:.0f} s · {torch.cuda.memory_allocated() / 1e9 if appareil == 'cuda' else 0:.2f} Go", flush=True)
    optimiseur = torch.optim.AdamW(marcheur.reseau.parameters(), lr=args.lr, weight_decay=0.01)
    planificateur = torch.optim.lr_scheduler.ReduceLROnPlateau(optimiseur, mode="max", factor=0.5, patience=2)   # la décroissance : ÷2 quand la validation stagne 2 époques
    journal = []
    t_app = time.time()
    meilleur = {"fondees": -1.0, "epoque": 0, "etat": copy.deepcopy(marcheur.reseau.state_dict())}
    sans_amelioration = 0
    epoque = 0
    while args.modele is None and (args.epoques == 0 or epoque < args.epoques):
        epoque += 1
        marcheur.reseau.train()
        total = 0.0
        t_e = time.time()
        for lot in tenseurs.lots(args.lot):
            optimiseur.zero_grad()
            perte = perte_cases_justes(marcheur.reseau(*lot[:8]), lot[8])
            perte.backward()
            torch.nn.utils.clip_grad_norm_(marcheur.reseau.parameters(), 1.0)
            optimiseur.step()
            total += float(perte) * lot[0].shape[0]
        duree_epoque = time.time() - t_e
        profil_remettre()
        t_v = time.time()
        ev = valider(marcheur, validation)
        duree_validation = time.time() - t_v
        profil_validation = profil_par_question()
        planificateur.step(ev["fondees"])
        journal.append({"phase": "imitation", "epoque": epoque, "perte": round(total / len(exemples), 4), "validation_fondees": ev["fondees"],
                        "validation_exact": ev["marcheur"], "lr": optimiseur.param_groups[0]["lr"], "duree_epoque_s": round(duree_epoque, 1)})
        if ev["fondees"] > meilleur["fondees"]:
            meilleur = {"fondees": ev["fondees"], "epoque": epoque, "etat": copy.deepcopy(marcheur.reseau.state_dict())}
            sans_amelioration = 0
        else:
            sans_amelioration += 1
        restantes = (args.epoques - epoque) if args.epoques else (args.patience - sans_amelioration)
        duree_moyenne = (time.time() - t_app) / epoque
        memoire_go = torch.cuda.memory_allocated() / 1e9 if appareil == "cuda" else 0.0
        tb.add_scalar("imitation/perte", total / len(exemples), epoque)
        tb.add_scalar("validation/fondees", ev["fondees"], epoque)
        tb.add_scalar("validation/exact", ev["marcheur"], epoque)
        tb.add_scalar("imitation/lr", optimiseur.param_groups[0]["lr"], epoque)
        tb.add_scalar("temps/epoque_s", duree_epoque, epoque)
        tb.add_scalar("temps/validation_s", duree_validation, epoque)
        tb.add_scalar("carte/memoire_go", memoire_go, epoque)
        tb.add_scalar("eta_minutes", restantes * duree_moyenne / 60, epoque)
        for k, v in profil_validation.items():
            if k != "questions":
                tb.add_scalar(f"profil_validation/{k}", v, epoque)
        journal[-1].update({"duree_validation_s": round(duree_validation, 1), "profil_validation": profil_validation})
        print(f"imitation {epoque}: perte {total / len(exemples):.3f} · validation : exact {ev['marcheur']:.1%} · fondées {ev['fondees']:.1%} (meilleur {meilleur['fondees']:.1%} à l'époque {meilleur['epoque']})"
              f" · lr {optimiseur.param_groups[0]['lr']:.1e} · époque {duree_epoque:.0f} s (carte seule) + validation {duree_validation:.0f} s"
              f" [par question : takalaya {profil_validation['takalaya_ms']} ms, encodage {profil_validation['encodage_python_ms']} ms, carte {profil_validation['carte_ms']} ms]"
              f" · carte {memoire_go:.1f} Go · reste ≈ {restantes * duree_moyenne / 60:.0f} min", flush=True)
        if args.epoques == 0 and sans_amelioration >= args.patience:
            print(f"plateau de validation : {args.patience} époques sans progrès, retour à l'époque {meilleur['epoque']}")
            break
    marcheur.reseau.load_state_dict(meilleur["etat"])
    duree_imitation = time.time() - t_app
    memoire_carte_go = round(torch.cuda.max_memory_allocated() / 1e9, 2) if appareil == "cuda" else 0.0
    if args.modele is None:   # le modèle d'imitation est sauvé avant le renforcement (un plantage du renforcement ne doit rien perdre)
        torch.save({"etat": marcheur.reseau.state_dict(), "roles": enc.noms_roles,
                    "forme": {"mode": args.mode, "sauts": args.sauts, "decision": args.decision, "d": args.d, "couches": args.couches}},
                   Path(f"{args.jeu}.marcheur{args.etiquette}.imitation.pt"))
    ev_imitation = test_final("test.imitation")
    print(f"test après imitation seule (époque {meilleur['epoque']}) : exact {ev_imitation['marcheur']:.1%} (strict {ev_imitation['marcheur_strict']:.1%}) · fondées {ev_imitation['fondees']:.1%}"
          f" · compose {ev_imitation['compose']:.1%} · borne {ev_imitation['borne']:.1%} · carte {memoire_carte_go} Go", flush=True)
    # le renforcement après le plateau, mesuré seul : le meilleur état par la validation est gardé
    t_rl = time.time()
    ligne_de_base: list[float] = []
    optimiseur = torch.optim.AdamW(marcheur.reseau.parameters(), lr=args.lr / 3, weight_decay=0.01)
    meilleur_rl = {"fondees": valider(marcheur, validation)["fondees"], "epoque": 0, "etat": copy.deepcopy(marcheur.reseau.state_dict())}
    for epoque in range(args.epoques_renforcement):
        r = epoque_renforcement(marcheur, optimiseur, train, exemples, args.lot_renforcement, appareil, ligne_de_base, tenseurs=tenseurs)
        ev = valider(marcheur, validation)
        journal.append({"phase": "renforcement", "epoque": epoque + 1, **r, "validation_fondees": ev["fondees"], "validation_exact": ev["marcheur"]})
        if ev["fondees"] > meilleur_rl["fondees"]:
            meilleur_rl = {"fondees": ev["fondees"], "epoque": epoque + 1, "etat": copy.deepcopy(marcheur.reseau.state_dict())}
        tb.add_scalar("renforcement/recompense", r["recompense_moyenne"], epoque + 1)
        tb.add_scalar("renforcement/validation_fondees", ev["fondees"], epoque + 1)
        tb.add_scalar("renforcement/validation_exact", ev["marcheur"], epoque + 1)
        print(f"renforcement {epoque + 1}: récompense {r['recompense_moyenne']:.3f} · validation : exact {ev['marcheur']:.1%} · fondées {ev['fondees']:.1%}"
              f" (meilleur {meilleur_rl['fondees']:.1%} à l'époque {meilleur_rl['epoque']})", flush=True)
    marcheur.reseau.load_state_dict(meilleur_rl["etat"])
    duree_rl = time.time() - t_rl
    # le vérificateur (le juge des candidats du faisceau) et le seuil de refus, calés sur l'entraînement et la validation
    verif = None
    courbe_seuil = None
    if marcheur.faisceau > 1 and args.epoques_verificateur > 0 and not getattr(marcheur.reseau, "verif_entraine", False):
        t_vf = time.time()
        verif = entrainer_verificateur(marcheur, train, epoques=args.epoques_verificateur)
        verif["duree_s"] = round(time.time() - t_vf)
        print(f"vérificateur : {verif['candidats']:,} candidats ({verif.get('positifs', 0):,} justes), perte {verif.get('perte')}, {verif['duree_s']} s", flush=True)
        ev_verif = evaluer(marcheur, validation, None)
        print(f"validation avec vérificateur (sans refus) : exact {ev_verif['marcheur']:.1%} · fondées {ev_verif['fondees']:.1%}", flush=True)
        tb.add_scalar("verificateur/validation_exact", ev_verif["marcheur"], 1)
        tb.add_scalar("verificateur/validation_fondees", ev_verif["fondees"], 1)
    if marcheur.faisceau > 1 and getattr(marcheur.reseau, "verif_entraine", False):
        if args.seuil == "auto":
            marcheur.seuil, courbe_seuil = choisir_seuil(marcheur, validation)
            print(f"seuil de refus calé sur la validation : {marcheur.seuil:.2f} · " + " ".join(f"[{c['seuil']:.2f}: {c['repondus']} rép., préc. {c['precision']:.0%}]" for c in courbe_seuil[::3]), flush=True)
        else:
            marcheur.seuil = float(args.seuil)
    ev_sans_refus = None
    if marcheur.faisceau > 1 and marcheur.seuil > 0:
        seuil_garde = marcheur.seuil
        marcheur.seuil = 0.0
        ev_sans_refus = test_final("test.sansrefus")
        print(f"test au faisceau avec le vérificateur, SANS refus : exact {ev_sans_refus['marcheur']:.1%} (strict {ev_sans_refus['marcheur_strict']:.1%}) · fondées {ev_sans_refus['fondees']:.1%}"
              f" · précision quand il répond {ev_sans_refus['precision_repondu']:.1%}", flush=True)
        marcheur.seuil = seuil_garde
    profil_remettre()
    t_test = time.time()
    ev = test_final("test")
    profil_test = {**profil_par_question(), "duree_s": round(time.time() - t_test, 1)}
    print(f"profil du test, par question : takalaya {profil_test['takalaya_ms']} ms · encodage Python {profil_test['encodage_python_ms']} ms · carte {profil_test['carte_ms']} ms"
          f" ({profil_test['duree_s']} s pour {profil_test['questions']:,} questions)", flush=True)
    tb.add_text("profil_test", json.dumps(profil_test))
    tb.close()
    ev_question = ev if entites_q is not None else None
    print(f"test final (imitation + renforcement, époque RL {meilleur_rl['epoque']}, faisceau {marcheur.faisceau}, seuil {marcheur.seuil:.2f}) : exact {ev['marcheur']:.1%} (strict {ev['marcheur_strict']:.1%}) · fondées {ev['fondees']:.1%}"
          f" · compose {ev['compose']:.1%} · borne {ev['borne']:.1%} · refus {ev['refus']} (justifiés {ev['refus_justifies']}) · précision quand il répond {ev['precision_repondu']:.1%} sur {ev['repondus']}", flush=True)
    if args.modele is None or verif is not None:   # le modèle final est sauvé AVANT l'éditabilité (un plantage de celle-ci ne doit rien perdre)
        torch.save({"etat": marcheur.reseau.state_dict(), "roles": enc.noms_roles,
                    "forme": {"mode": args.mode, "sauts": args.sauts, "decision": args.decision, "d": args.d, "couches": args.couches,
                              "faisceau": marcheur.faisceau, "seuil": marcheur.seuil, "verif_entraine": bool(getattr(marcheur.reseau, "verif_entraine", False))}},
                   Path(f"{args.jeu}.marcheur{args.etiquette}.pt"))
    ed = editabilite(marcheur, test, args.editabilite) if args.editabilite else None
    rapport = {"borne": borne, "test_sans_refus": ev_sans_refus, "borne_test": mesurer_borne(prepares, seulement_test=True), "test": ev, "test_imitation_seule": ev_imitation,
               "test_depart_question": ev_question, "depart": "question" if entites_q is not None else "titres",
               "mode": args.mode, "sauts": args.sauts, "decision": args.decision, "d": args.d, "couches": args.couches, "lot": args.lot, "lr": args.lr,
               "editabilite": ed, "journal": journal, "meilleure_epoque_imitation": meilleur["epoque"], "meilleure_epoque_renforcement": meilleur_rl["epoque"],
               "exemples_imitation": len(exemples), "entrainement": len(train), "validation": len(validation), "test_questions": len(test), "k": K, "h": H,
               "parametres": sum(x.numel() for x in marcheur.reseau.parameters()), "carte": carte, "memoire_carte_go": memoire_carte_go, "memoire_go": round(rss_go, 1),
               "duree_imitation_s": round(duree_imitation), "duree_renforcement_s": round(duree_rl), "duree_s": round(time.time() - t0),
               "profil_test": profil_test, "tensorboard": nom_run, "faisceau": marcheur.faisceau, "seuil": marcheur.seuil, "verificateur": verif,
               "courbe_seuil": courbe_seuil, "demos": args.demos}
    if args.modele is None or verif is not None:
        torch.save({"etat": marcheur.reseau.state_dict(), "roles": enc.noms_roles,
                    "forme": {"mode": args.mode, "sauts": args.sauts, "decision": args.decision, "d": args.d, "couches": args.couches,
                              "faisceau": marcheur.faisceau, "seuil": marcheur.seuil, "verif_entraine": bool(getattr(marcheur.reseau, "verif_entraine", False))}},
                   Path(f"{args.jeu}.marcheur{args.etiquette}.pt"))
    Path(f"{args.jeu}.marcheur{args.etiquette}.json").write_text(json.dumps(rapport, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in ev.items() if k != "par_type"}, ensure_ascii=False))
    print(f"relations offertes par pas (mode relations) : {ev['relations_par_pas']} · cibles par second niveau : {ev['cibles_par_second_niveau']}")
    for t, c in ev["par_type"].items():
        print(f"  {t:<18} marcheur {c['marcheur']:.1%} (fondées {c['fondees_taux']:.1%}) · compose {c['compose_taux']:.1%} · borne {c['borne_taux']:.1%} · causes {c['causes']}")
    if ed:
        print(f"éditabilité : {ed['suivent']} / {ed['total']} suivent · {ed['restent']} restent · {ed['autres']} autres")
    print(f"durée totale {time.time() - t0:.0f} s (imitation {duree_imitation:.0f} s, renforcement {duree_rl:.0f} s) sur {carte} · carte {memoire_carte_go} Go · mémoire {rss_go:.1f} Go")


if __name__ == "__main__":
    main()
