#!/usr/bin/env python3
"""L'imitation du pilote sur les démonstrations pointées (`demonstrations.py`), à une taille donnée (PLAN-REFLEXION §9).

    cd poc && ../.venv/bin/python pilote/entrainer.py --taille 5m --epoques 6 --sortie data/modeles/pilote-5m.pt

À quoi ça sert : apprendre, par imitation de la politique écrite, à choisir l'action suivante dans ce que takalaya permet et à écrire la
phrase. Toute une démonstration passe en un seul passage du réseau (l'attention par pas, `modele.masque_d_attention`) ; la perte est
l'entropie croisée de chaque choix SOUS SON MASQUE (le réseau ne paie jamais pour une action que takalaya interdit).

Validation : 1 % des questions (crc32 de la question, comme le modèle actuel) ; le modèle gardé est celui de la meilleure perte de
validation. La carte est partagée avec un autre entraînement : la mémoire du processus est bornée (`--fraction`, 0,3 par défaut).
"""

from __future__ import annotations

import argparse
import glob
import json
import math
import pickle
import random
import re
import sys
import time
import zlib
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from pilote.etat import (A_DEUX_NOEUDS, A_UN_NOEUD, CALQUE_0, ETENDUE_MAX, S_FOLLOW, S_NOTE, S_RECALL, S_RESOLVE, SANS,  # noqa: E402
                         SORTES, descriptif_de_relation)
from pilote.modele import G_NOEUD, G_QTOK, NOM_MAX, TAILLES, TRAITS, Encodeur, construire_reseau, nombre_de_parametres  # noqa: E402

TOKENISEUR = RACINE_POC / "data" / "modeles" / "pilote.tokeniseur.json"


def descriptifs(tok, relations) -> list[list[int]]:
    return [tok.encode(descriptif_de_relation(r)).ids for r in relations]


def en_validation(question: str) -> bool:
    return zlib.crc32(question.encode("utf-8")) % 100 == 0


def cle_de_validation(r: dict) -> str:
    """La clé du partage entraînement / validation d'une démonstration : sa question ; pour un tour de conversation, la question plus le
    nombre de faits présentés et le tour (« What is my sister called? » revient dans des milliers de conversations : par la question seule,
    toutes seraient d'un seul côté)."""
    if "faits" in r:
        return f"{r['question']}|{len(r['faits'])}|{r.get('tour')}"
    return r["question"]


def entrees_de_say(say: list) -> list:
    """Les entrées de la phrase (ce que le réseau a écrit avant chaque position) : chaque morceau sauf le dernier, un nœud recopié étant
    représenté par son premier slot."""
    return [(g, v if g == 0 else v[0]) for g, v in say[:-1]]


def decision_complete(d: tuple) -> tuple:
    """Une décision enregistrée sous sa forme du plan 2 : (sorte, a, b, relation, début, fin, sortes permises en bits, a permis, b permis,
    relations permises, portée, portées permises, début 2, fin 2, sources permises). Une démonstration d'avant le plan 2 en a 10 champs."""
    return tuple(d) + (-1, [], -1, -1, []) if len(d) == 10 else tuple(d)


def sequence_de(enc: Encodeur, r: dict):
    """La séquence d'éléments d'une démonstration (avec ses faits et ses calques présentés, au plan 2)."""
    return enc.sequence(r["q"], r["blocs"], len(r["decisions"]), fin=r["decisions"][-1][0], say_entrees=entrees_de_say(r["say"]),
                        faits=r.get("faits"), calques=r.get("calques"))


def position_de_portee(s, portee: int) -> int:
    """L'indice dans la séquence d'une portée (SANS, un slot, CALQUE_0 + j)."""
    if portee == SANS:
        return s.idx_sans
    if portee >= CALQUE_0:
        return s.idx_calque[portee - CALQUE_0]
    return s.idx_slot[portee]


def position_de_a(s, sorte: int, a: int) -> int:
    """L'indice du premier argument : un fait pour `recall`, un slot sinon."""
    return s.idx_fait[a] if sorte == S_RECALL else s.idx_slot[a]


def cibles_et_masques(r: dict, s, nq: int) -> tuple[list, dict]:
    """Les cibles de chaque décision (indices dans la séquence) et les masques en listes de (k, indice), communs aux trois collations.
    Rend ([(idx_act, sorte, a, b, rel, début, fin, début 2, fin 2, portée, bits)], {masque: [(k, j)]})."""
    cibles, ix = [], {k: [] for k in ("m_a", "m_b", "m_rel", "m_fin", "m_src", "m_fin2", "m_portee")}
    for k, d in enumerate(r["decisions"]):
        (sorte, ka, kb, rel, debut, fin, bits, m_a, m_b, m_rel, portee, m_portee, debut2, fin2, m_src) = decision_complete(d)
        c = [s.idx_act[k], sorte, -1, -1, -1, -1, -1, -1, -1, -1, bits]
        if sorte == S_FOLLOW or sorte in A_DEUX_NOEUDS or sorte in A_UN_NOEUD or sorte == S_RECALL:
            c[2] = position_de_a(s, sorte, ka)
            ix["m_a"] += [(k, position_de_a(s, sorte, x)) for x in m_a]
        if sorte in A_DEUX_NOEUDS:
            c[3] = s.idx_slot[kb]
            ix["m_b"] += [(k, s.idx_slot[x]) for x in m_b]
        if sorte == S_FOLLOW:
            c[4] = s.idx_sortie[(ka, rel)]
            ix["m_rel"] += [(k, s.idx_sortie[(ka, x)]) for x in m_rel]
        if sorte in (S_RESOLVE, S_NOTE):
            if 0 <= debut and 0 <= fin < nq:
                c[5], c[6] = s.idx_q[debut], s.idx_q[fin]
                ix["m_fin"] += [(k, s.idx_q[j]) for j in range(debut, min(nq, debut + ETENDUE_MAX))]
            elif debut <= -2:                      # `resolve` d'un slot de texte (la valeur d'une affirmation relue)
                c[5] = s.idx_slot[-2 - debut]
            ix["m_src"] += [(k, s.idx_slot[x]) for x in m_src]
        if sorte == S_NOTE and 0 <= debut2 and 0 <= fin2 < nq:
            c[7], c[8] = s.idx_q[debut2], s.idx_q[fin2]
            # §16 : les fins permises de la valeur notée (une limite de phrase ou de syntagme), quand la démonstration les porte
            fins2 = set(r["fins2"]) if "fins2" in r else None
            ix["m_fin2"] += [(k, s.idx_q[j]) for j in range(debut2, min(nq, debut2 + ETENDUE_MAX)) if fins2 is None or j in fins2]
        if portee != -1:
            c[9] = position_de_portee(s, portee)
            ix["m_portee"] += [(k, position_de_portee(s, x)) for x in m_portee]
        cibles.append(c)
    return cibles, ix


CIBLES = ("idx_act", "sorte", "a", "b", "rel_cible", "debut", "fin", "debut2", "fin2", "portee")


def collationner(recs: list[dict], enc: Encodeur):
    """Un lot de démonstrations → les tenseurs du réseau (entrée, cibles et masques de chaque choix).

    Ce qu'elle fait : remplit des tableaux numpy (une ligne par démonstration, les masques par listes d'indices posées en une fois),
    puis une seule conversion en tenseur par champ. Mêmes tenseurs que `collationner_temoin`."""
    import numpy as np
    import torch
    seqs = [sequence_de(enc, r) for r in recs]
    B = len(recs)
    S = max(len(s.genre) for s in seqs)
    A = max(len(r["decisions"]) for r in recs)
    P = max(len(s.idx_say) for s in seqs)
    R = len(enc.descriptifs)
    L = NOM_MAX
    NS = len(SORTES)
    i64, bo = np.int64, np.bool_
    a = {"genre": np.zeros((B, S), i64), "jeton": np.zeros((B, S), i64), "pos": np.zeros((B, S), i64), "ne": np.zeros((B, S), i64),
         "say": np.zeros((B, S), bo), "rel": np.full((B, S), -1, i64), "traits": np.zeros((B, S, len(TRAITS)), i64),
         "nom": np.zeros((B, S, L), i64), "nom2": np.zeros((B, S, L), i64), "m_sorte": np.zeros((B, A, NS), bo),
         "idx_say": np.full((B, P), -1, i64), "say_vocab": np.full((B, P), -1, i64)}
    for c in CIBLES:
        a[c] = np.full((B, A), -1, i64)
    # les masques booléens : des listes d'indices, posées en une fois à la fin
    ix = {k: [] for k in ("sac", "m_q", "m_noeuds", "m_a", "m_b", "m_rel", "m_fin", "m_src", "m_fin2", "m_portee", "say_copie")}
    bits_ = np.array([1 << j for j in range(NS)])
    for i, (r, s) in enumerate(zip(recs, seqs)):
        n = len(s.genre)
        a["genre"][i, :n] = s.genre
        a["jeton"][i, :n] = s.jeton
        a["pos"][i, :n] = s.pos
        a["ne"][i, :n] = s.ne
        a["say"][i, :n] = s.say
        a["rel"][i, :n] = s.rel
        a["traits"][i, :n] = s.traits
        for j, nom in enumerate(s.nom):
            if nom:
                a["nom"][i, j, :len(nom)] = nom
            nom2 = s.nom2[j]
            if nom2:
                a["nom2"][i, j, :len(nom2)] = nom2
            sac = s.sac[j]
            if sac:
                ix["sac"] += [(i, j, x) for x in sac]
        ix["m_q"] += [(i, j) for j in s.idx_q]
        ix["m_noeuds"] += [(i, j) for j in s.idx_slot]
        cibles, masques = cibles_et_masques(r, s, len(s.idx_q))
        for k, c in enumerate(cibles):
            for nom_c, v in zip(CIBLES, c[:-1]):
                a[nom_c][i, k] = v
            a["m_sorte"][i, k] = (c[-1] & bits_) > 0
        for m, liste in masques.items():
            ix[m] += [(i, k, j) for k, j in liste]
        for p, (genre, valeur) in enumerate(r["say"][:len(s.idx_say)]):
            a["idx_say"][i, p] = s.idx_say[p]
            if genre == 0:
                a["say_vocab"][i, p] = valeur
            else:
                ix["say_copie"] += [(i, p, s.idx_slot[x]) for x in valeur]
    formes = {"sac": (B, S, R), "m_q": (B, S), "m_noeuds": (B, S), "m_a": (B, A, S), "m_b": (B, A, S), "m_rel": (B, A, S),
              "m_fin": (B, A, S), "m_src": (B, A, S), "m_fin2": (B, A, S), "m_portee": (B, A, S), "say_copie": (B, P, S)}
    for k, forme in formes.items():
        m = np.zeros(forme, bo)
        if ix[k]:
            m[tuple(np.array(ix[k]).T)] = True
        a[k] = m
    lot = {k: torch.from_numpy(v) for k, v in a.items()}
    desc = np.zeros((R, L), i64)
    for k, x in enumerate(enc.descriptifs):
        desc[k, :len(x)] = x
    lot["descriptifs"] = torch.from_numpy(desc)
    return lot


CHAMPS = ("genre", "jeton", "pos", "ne", "say", "rel")
MASQUES = {"sac": 3, "m_q": 2, "m_noeuds": 2, "m_a": 3, "m_b": 3, "m_rel": 3, "m_fin": 3, "m_src": 3, "m_fin2": 3, "m_portee": 3,
           "say_copie": 3}
CIBLES_A = CIBLES


def compacter(rec: dict, enc: Encodeur) -> dict:
    """Une démonstration réduite une fois pour toutes à des tableaux d'entiers courts (int16) : les champs des éléments [S, 6 + traits +
    nom + nom2], les cibles des décisions [A, 10], les sortes permises [A, 15], la phrase [P, 2], et chaque masque en liste d'indices (sans
    la ligne du lot). Environ 12 Ko par démonstration ; `collationner_compacts` en fait un lot sans repasser par `Encodeur.sequence`."""
    import numpy as np
    lot = collationner([rec], enc)
    S = lot["genre"].shape[1]
    dense = np.concatenate([np.stack([lot[k][0].numpy().astype(np.int16) for k in CHAMPS], 1),
                            lot["traits"][0].numpy().astype(np.int16), lot["nom"][0].numpy().astype(np.int16),
                            lot["nom2"][0].numpy().astype(np.int16)], 1)
    c = {"dense": dense, "S": S,
         "cibles": np.stack([lot[k][0].numpy() for k in CIBLES_A], 1).astype(np.int16),
         "m_sorte": lot["m_sorte"][0].numpy(),
         "phrase": np.stack([lot["idx_say"][0].numpy(), lot["say_vocab"][0].numpy()], 1).astype(np.int16)}
    for k in MASQUES:
        c[k] = np.argwhere(lot[k][0].numpy()).astype(np.int16)
    return c


def collationner_compacts(cs: list[dict], R: int, descriptifs_tenseur):
    """Un lot depuis des démonstrations compactées (`compacter`) : mêmes tenseurs que `collationner`."""
    import numpy as np
    import torch
    B = len(cs)
    S = max(c["S"] for c in cs)
    A = max(len(c["cibles"]) for c in cs)
    P = max(len(c["phrase"]) for c in cs)
    F_ = len(TRAITS)
    NS = len(SORTES)
    dense = np.zeros((B, S, len(CHAMPS) + F_ + 2 * NOM_MAX), np.int64)
    dense[:, :, CHAMPS.index("rel")] = -1
    cibles = np.full((B, A, len(CIBLES_A)), -1, np.int64)
    m_sorte = np.zeros((B, A, NS), np.bool_)
    phrase = np.full((B, P, 2), -1, np.int64)
    for i, c in enumerate(cs):
        dense[i, :c["S"]] = c["dense"]
        cibles[i, :len(c["cibles"])] = c["cibles"]
        m_sorte[i, :len(c["m_sorte"])] = c["m_sorte"]
        phrase[i, :len(c["phrase"])] = c["phrase"]
    lot = {k: torch.from_numpy(np.ascontiguousarray(dense[:, :, j])) for j, k in enumerate(CHAMPS)}
    lot["say"] = lot["say"].bool()
    n = len(CHAMPS)
    lot["traits"] = torch.from_numpy(np.ascontiguousarray(dense[:, :, n:n + F_]))
    lot["nom"] = torch.from_numpy(np.ascontiguousarray(dense[:, :, n + F_:n + F_ + NOM_MAX]))
    lot["nom2"] = torch.from_numpy(np.ascontiguousarray(dense[:, :, n + F_ + NOM_MAX:]))
    for j, k in enumerate(CIBLES_A):
        lot[k] = torch.from_numpy(np.ascontiguousarray(cibles[:, :, j]))
    lot["m_sorte"] = torch.from_numpy(m_sorte)
    lot["idx_say"] = torch.from_numpy(np.ascontiguousarray(phrase[:, :, 0]))
    lot["say_vocab"] = torch.from_numpy(np.ascontiguousarray(phrase[:, :, 1]))
    formes = {"sac": (B, S, R), "m_q": (B, S), "m_noeuds": (B, S), "m_a": (B, A, S), "m_b": (B, A, S), "m_rel": (B, A, S),
              "m_fin": (B, A, S), "m_src": (B, A, S), "m_fin2": (B, A, S), "m_portee": (B, A, S), "say_copie": (B, P, S)}
    for k, forme in formes.items():
        m = np.zeros(forme, np.bool_)
        morceaux = [np.concatenate([np.full((len(c[k]), 1), i, np.int64), c[k]], 1) for i, c in enumerate(cs) if len(c[k])]
        if morceaux:
            m[tuple(np.concatenate(morceaux).T)] = True
        lot[k] = torch.from_numpy(m)
    lot["descriptifs"] = descriptifs_tenseur
    return lot


def _compacter_ouvrier(args):
    recs, descr = args
    enc = Encodeur(descr)
    return [compacter(r, enc) for r in recs]


def compacter_tout(recs: list[dict], enc: Encodeur, processus: int = 8) -> list[dict]:
    """Toutes les démonstrations compactées, en parallèle (une fois au début de l'entraînement)."""
    import multiprocessing as mp
    morceaux = [recs[k:k + 2000] for k in range(0, len(recs), 2000)]
    with mp.get_context("fork").Pool(processus) as pool:
        return [c for part in pool.imap(_compacter_ouvrier, [(m, enc.descriptifs) for m in morceaux]) for c in part]


def collationner_temoin(recs: list[dict], enc: Encodeur):
    """La première version de `collationner` (un petit tenseur par champ et par élément : 183 ms par lot de 128, audit
    d'optimisation n° 2 §1.1), gardée en témoin : `tests/test_pilote_modele.py` vérifie que les deux rendent les mêmes tenseurs. Les
    champs du plan 2 (second nom, portée, second intervalle, sources) y sont écrits champ par champ, sans `cibles_et_masques`."""
    import torch
    seqs = [sequence_de(enc, r) for r in recs]
    B = len(recs)
    S = max(len(s.genre) for s in seqs)
    A = max(len(r["decisions"]) for r in recs)
    P = max(len(s.idx_say) for s in seqs)
    R = len(enc.descriptifs)
    NS = len(SORTES)
    z = lambda *forme, v=0, t=torch.long: torch.full(forme, v, dtype=t)  # noqa: E731
    lot = {"genre": z(B, S), "jeton": z(B, S), "pos": z(B, S), "ne": z(B, S), "say": z(B, S, t=torch.bool), "rel": z(B, S, v=-1),
           "traits": z(B, S, len(TRAITS)), "nom": z(B, S, NOM_MAX), "nom2": z(B, S, NOM_MAX), "sac": z(B, S, R, t=torch.bool),
           "idx_act": z(B, A, v=-1), "sorte": z(B, A, v=-1), "m_sorte": z(B, A, NS, t=torch.bool), "a": z(B, A, v=-1), "b": z(B, A, v=-1),
           "rel_cible": z(B, A, v=-1), "debut": z(B, A, v=-1), "fin": z(B, A, v=-1), "debut2": z(B, A, v=-1), "fin2": z(B, A, v=-1),
           "portee": z(B, A, v=-1), "m_a": z(B, A, S, t=torch.bool),
           "m_b": z(B, A, S, t=torch.bool), "m_rel": z(B, A, S, t=torch.bool), "m_fin": z(B, A, S, t=torch.bool),
           "m_src": z(B, A, S, t=torch.bool), "m_fin2": z(B, A, S, t=torch.bool), "m_portee": z(B, A, S, t=torch.bool),
           "m_q": z(B, S, t=torch.bool), "m_noeuds": z(B, S, t=torch.bool),
           "idx_say": z(B, P, v=-1), "say_vocab": z(B, P, v=-1), "say_copie": z(B, P, S, t=torch.bool)}
    d = enc.descriptifs
    desc = torch.zeros(R, NOM_MAX, dtype=torch.long)
    for k, x in enumerate(d):
        desc[k, :len(x)] = torch.tensor(x)
    lot["descriptifs"] = desc
    for i, (r, s) in enumerate(zip(recs, seqs)):
        n = len(s.genre)
        lot["genre"][i, :n] = torch.tensor(s.genre)
        lot["jeton"][i, :n] = torch.tensor(s.jeton)
        lot["pos"][i, :n] = torch.tensor(s.pos)
        lot["ne"][i, :n] = torch.tensor(s.ne)
        lot["say"][i, :n] = torch.tensor(s.say)
        lot["rel"][i, :n] = torch.tensor(s.rel)
        lot["traits"][i, :n] = torch.tensor(s.traits)
        for j, nom in enumerate(s.nom):
            if nom:
                lot["nom"][i, j, :len(nom)] = torch.tensor(nom)
            if s.nom2[j]:
                lot["nom2"][i, j, :len(s.nom2[j])] = torch.tensor(s.nom2[j])
        for j, sac in enumerate(s.sac):
            if sac:
                lot["sac"][i, j, list(sac)] = True
        lot["m_q"][i, s.idx_q] = True
        if s.idx_slot:
            lot["m_noeuds"][i, s.idx_slot] = True
        q_de = {k: s.idx_q[k] for k in range(len(s.idx_q))}
        for k, dec in enumerate(r["decisions"]):
            (sorte, a, b, rel, debut, fin, bits, m_a, m_b, m_rel, portee, m_portee, debut2, fin2, m_src) = decision_complete(dec)
            lot["idx_act"][i, k] = s.idx_act[k]
            lot["sorte"][i, k] = sorte
            lot["m_sorte"][i, k] = torch.tensor([(bits >> j) & 1 == 1 for j in range(NS)])
            if sorte == S_FOLLOW or sorte in A_DEUX_NOEUDS or sorte in A_UN_NOEUD:
                lot["a"][i, k] = s.idx_slot[a]
                lot["m_a"][i, k, [s.idx_slot[x] for x in m_a]] = True
            if sorte == S_RECALL:
                lot["a"][i, k] = s.idx_fait[a]
                lot["m_a"][i, k, [s.idx_fait[x] for x in m_a]] = True
            if sorte in A_DEUX_NOEUDS:
                lot["b"][i, k] = s.idx_slot[b]
                lot["m_b"][i, k, [s.idx_slot[x] for x in m_b]] = True
            if sorte == S_FOLLOW:
                lot["rel_cible"][i, k] = s.idx_sortie[(a, rel)]
                lot["m_rel"][i, k, [s.idx_sortie[(a, x)] for x in m_rel]] = True
            if sorte in (S_RESOLVE, S_NOTE) and debut >= 0 and fin in q_de:
                lot["debut"][i, k] = q_de[debut]
                lot["fin"][i, k] = q_de[fin]
                lot["m_fin"][i, k, [q_de[j] for j in range(debut, min(len(s.idx_q), debut + ETENDUE_MAX))]] = True
            if sorte == S_RESOLVE and debut <= -2:
                lot["debut"][i, k] = s.idx_slot[-2 - debut]
            if sorte in (S_RESOLVE, S_NOTE) and m_src:
                lot["m_src"][i, k, [s.idx_slot[x] for x in m_src]] = True
            if sorte == S_NOTE and debut2 >= 0 and fin2 in q_de:
                lot["debut2"][i, k] = q_de[debut2]
                lot["fin2"][i, k] = q_de[fin2]
                lot["m_fin2"][i, k, [q_de[j] for j in range(debut2, min(len(s.idx_q), debut2 + ETENDUE_MAX))
                                     if "fins2" not in r or j in r["fins2"]]] = True
            if portee != -1:
                lot["portee"][i, k] = position_de_portee(s, portee)
                lot["m_portee"][i, k, [position_de_portee(s, x) for x in m_portee]] = True
        for p, (genre, valeur) in enumerate(r["say"][:len(s.idx_say)]):
            lot["idx_say"][i, p] = s.idx_say[p]
            if genre == 0:
                lot["say_vocab"][i, p] = valeur
            else:
                lot["say_copie"][i, p, [s.idx_slot[x] for x in valeur]] = True
    return lot


def longueur(r: dict) -> int:
    """La longueur d'une démonstration qui range les lots (des démonstrations de longueurs voisines vont ensemble)."""
    return len(r["q"]) + 6 * len(r["decisions"]) + len(r["say"]) + len(r.get("faits") or ()) + len(r.get("calques") or ())


class Lots:
    """Les démonstrations en lots de longueurs voisines (moins de remplissage), mélangés à chaque époque."""

    def __init__(self, recs: list[dict] | None, par_lot: int, graine: int = 0, longueurs: list[int] | None = None) -> None:
        self.recs = recs
        self.par_lot = par_lot
        self.graine = graine
        self.longueurs = longueurs if longueurs is not None else [longueur(r) for r in recs]

    def epoque(self, e: int) -> list[list[int]]:
        rng = random.Random(self.graine + e)
        ordre = sorted(range(len(self.longueurs)), key=lambda i: (self.longueurs[i], rng.random()))
        lots = [ordre[k:k + self.par_lot] for k in range(0, len(ordre), self.par_lot)]
        rng.shuffle(lots)
        return lots


class _Collation:
    def __init__(self, recs, enc):
        self.recs, self.enc = recs, enc

    def __call__(self, idx):
        return collationner([self.recs[i] for i in idx[0]], self.enc)


class JeuDeLots:
    """Le lot k de l'époque e, collationné dans un ouvrier : les ouvriers restent vivants d'une époque à l'autre (`persistent_workers`),
    chacun recalcule l'ordre des lots d'une époque (déterministe, `Lots.epoque`) au premier lot qu'il en reçoit."""

    def __init__(self, lots: "Lots", compacts: list[dict], R: int, desc) -> None:
        self.lots, self.compacts, self.R, self.desc = lots, compacts, R, desc
        self.epoque_vue, self.ordre = None, None

    def __getitem__(self, cle):
        e, k = cle
        if e != self.epoque_vue:
            self.epoque_vue, self.ordre = e, self.lots.epoque(e)
        return collationner_compacts([self.compacts[i] for i in self.ordre[k]], self.R, self.desc)


class Echantillons:
    """Les clés (époque, k) d'une époque, dans l'ordre ; `epoque` se change entre deux époques."""

    def __init__(self, n_lots: int) -> None:
        self.n, self.epoque = n_lots, 0

    def __iter__(self):
        return iter([(self.epoque, k) for k in range(self.n)])

    def __len__(self):
        return self.n


def decouper(lot: dict, k: int) -> list[dict]:
    """Un lot coupé en k morceaux le long de la dimension des démonstrations (les descriptifs des relations sont partagés)."""
    if k <= 1:
        return [lot]
    B = lot["genre"].shape[0]
    pas = -(-B // k)
    return [{c: (v if c == "descriptifs" else v[i:i + pas]) for c, v in lot.items()} for i in range(0, B, pas)]


def charger_demonstrations(motif: str) -> list[dict]:
    recs = []
    for chemin in sorted(glob.glob(motif)):
        recs += pickle.load(open(chemin, "rb"))
    return recs


def main(argv: list[str] | None = None) -> None:
    import torch
    from intellect.requetes import RELATIONS
    from pilote.jetons import charger
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--demonstrations", nargs="+", default=[str(RACINE_POC / "data" / "jeux" / "pilote" / "v2" / "train.*.pkl")],
                   help="un ou plusieurs motifs ; « motif:k » répète k fois ces démonstrations (le jeu de code, petit)")
    p.add_argument("--taille", choices=sorted(TAILLES), default="5m")
    p.add_argument("--epoques", type=int, default=6)
    p.add_argument("--par-lot", type=int, default=128)
    p.add_argument("--lr", type=float, default=None)
    p.add_argument("--sortie", type=Path, required=True)
    p.add_argument("--limite", type=int, default=None)
    p.add_argument("--fraction", type=float, default=0.3, help="la part de la carte que ce processus peut prendre")
    p.add_argument("--appareil", default="cuda")
    p.add_argument("--ouvriers", type=int, default=6)
    p.add_argument("--sans-table", action="store_true", help="§16 : aucune relation de la table de 2Wiki présentée (les démonstrations "
                   "de la prose sont celles de `demonstrations.py --generique`) ; le modèle se sauve avec une liste de relations vide")
    p.add_argument("--accumulation", type=int, default=1, help="chaque lot coupé en k morceaux, gradients additionnés (même lot effectif, "
                   "moins de mémoire : la part de carte de 0,3 ne suffit pas aux 15 M et 33 M en lots de 128)")
    args = p.parse_args(argv)
    tok = charger(TOKENISEUR)
    relations = () if args.sans_table else RELATIONS
    enc = Encodeur(descriptifs(tok, relations))
    t0 = time.time()
    # les démonstrations sont compactées fichier par fichier (`compacter`), et seules celles de validation restent entières : toutes
    # chargées d'un coup, les 367 445 démonstrations sans table prenaient 13,7 Go, copiés page par page dans chaque ouvrier du compactage
    # (le 28 octobre, la mémoire et l'échange saturés). Même ordre, mêmes longueurs, donc mêmes lots qu'en les chargeant toutes.
    compacts, longueurs, val = [], [], []
    for motif in args.demonstrations:
        motif, _, k = motif.rpartition(":") if re.search(r":\d+$", motif) else (motif, "", "1")
        n_lus = 0
        for chemin in sorted(glob.glob(motif)):
            if args.limite and n_lus >= args.limite:
                break
            lus = pickle.load(open(chemin, "rb"))
            if args.limite:
                lus = lus[:args.limite - n_lus]
            n_lus += len(lus)
            val += [r for r in lus if en_validation(cle_de_validation(r))]
            train_ = [r for r in lus if not en_validation(cle_de_validation(r))]
            for c, l in zip(compacter_tout(train_, enc, args.ouvriers + 2), map(longueur, train_)):
                compacts += [c] * int(k)
                longueurs += [l] * int(k)
            del lus, train_
        print(f"  {motif} : {n_lus:,} démonstrations × {k} ({time.time() - t0:.0f} s)", flush=True)
    print(f"{len(compacts):,} démonstrations d'entraînement (compactées), {len(val):,} de validation ({time.time() - t0:.0f} s)", flush=True)
    if args.appareil == "cuda":
        torch.cuda.set_per_process_memory_fraction(args.fraction)
    torch.manual_seed(0)
    config = TAILLES[args.taille]
    reseau = construire_reseau(vocabulaire=tok.get_vocab_size(), relations=len(relations), **config).to(args.appareil)
    n_param = nombre_de_parametres(reseau)
    print(f"taille {args.taille} : {n_param:,} paramètres ({config})", flush=True)
    lr = args.lr or (2e-3 if config["d"] <= 256 else 1e-3 if config["d"] <= 384 else 6e-4)
    opt = torch.optim.AdamW(reseau.parameters(), lr=lr, weight_decay=0.01, betas=(0.9, 0.98), fused=args.appareil == "cuda")
    lots_train = Lots(None, args.par_lot, longueurs=longueurs)
    lots_val = Lots(val, args.par_lot).epoque(0)
    pas_total = args.epoques * math.ceil(len(compacts) / args.par_lot)
    echauffement = max(1, min(1000, pas_total // 20))
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: min(1, (s + 1) / echauffement) *
                                              (0.1 + 0.9 * 0.5 * (1 + math.cos(math.pi * min(1, s / pas_total)))))
    def chargeur(ensemble, lots):
        return torch.utils.data.DataLoader(lots, batch_size=1, num_workers=args.ouvriers,
                                           collate_fn=_Collation(ensemble, enc), prefetch_factor=4 if args.ouvriers else None)
    desc = collationner(val[:1], enc)["descriptifs"]
    echantillons = Echantillons(len(lots_train.epoque(0)))
    chargeur_train = torch.utils.data.DataLoader(JeuDeLots(lots_train, compacts, len(relations), desc), batch_size=None, sampler=echantillons,
                                                 num_workers=args.ouvriers, persistent_workers=args.ouvriers > 0,
                                                 prefetch_factor=4 if args.ouvriers else None, pin_memory=args.appareil == "cuda")
    meilleure, journal = float("inf"), []
    pas = 0
    dtype = torch.bfloat16 if args.appareil == "cuda" else torch.float32

    def vers(lot):
        return {k: v.to(args.appareil, non_blocking=True) for k, v in lot.items()}
    for e in range(args.epoques):
        reseau.train()
        t_e = time.time()
        somme, n = torch.zeros((), device=args.appareil), 0
        echantillons.epoque = e
        for lot in chargeur_train:
            lot = vers(lot)
            opt.zero_grad(set_to_none=True)
            for morceau in decouper(lot, args.accumulation):
                with torch.autocast(args.appareil, dtype=dtype, enabled=args.appareil == "cuda"):
                    H = reseau(morceau)
                    perte, _ = reseau.perte(H, morceau)
                (perte / args.accumulation).backward()
            torch.nn.utils.clip_grad_norm_(reseau.parameters(), 1.0)
            opt.step()
            sched.step()
            pas += 1
            somme, n = somme + perte.detach(), n + 1          # sur la carte : lue seulement tous les 200 pas
            if pas % 200 == 0:
                print(f"  époque {e + 1} pas {pas:,} / {pas_total:,} · perte {float(somme) / n:.4f} · {time.time() - t_e:.0f} s", flush=True)
        reseau.eval()
        vs, vn, det = 0.0, 0, {}
        with torch.no_grad():
            for lot in chargeur(val, lots_val):
                for morceau in decouper(vers(lot), args.accumulation):
                    with torch.autocast(args.appareil, dtype=dtype, enabled=args.appareil == "cuda"):
                        H = reseau(morceau)
                        perte, d = reseau.perte(H, morceau)
                    vs, vn = vs + float(perte) / args.accumulation, vn + 1 / args.accumulation
                    for k, v in d.items():
                        det[k] = det.get(k, 0.0) + float(v) / args.accumulation
        val_perte = vs / max(1, vn)
        somme = float(somme)
        ligne = {"epoque": e + 1, "perte": round(somme / max(1, n), 5), "validation": round(val_perte, 5),
                 "validation_par_sortie": {k: round(v / max(1, vn), 5) for k, v in det.items()}, "duree_s": round(time.time() - t_e)}
        journal.append(ligne)
        print(json.dumps(ligne, ensure_ascii=False), flush=True)
        if val_perte < meilleure:
            meilleure = val_perte
            args.sortie.parent.mkdir(parents=True, exist_ok=True)
            torch.save({"etat": reseau.state_dict(), "config": reseau.config, "taille": args.taille, "parametres": n_param,
                        "relations": list(relations), "tokeniseur": str(TOKENISEUR), "journal": journal, "epoque": e + 1,
                        "demonstrations": args.demonstrations}, args.sortie)
    resume = {"taille": args.taille, "parametres": n_param, "config": config, "journal": journal, "duree_s": round(time.time() - t0),
              "demonstrations": len(compacts), "validation": len(val), "meilleure_validation": meilleure}
    if args.appareil == "cuda":
        resume["pic_carte_go"] = round(torch.cuda.max_memory_allocated() / 2**30, 2)
    args.sortie.with_suffix(".json").write_text(json.dumps(resume, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(resume, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
