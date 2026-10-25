"""La politique du monde A, première pièce apprise : un réseau à pointeur qui choisit la réponse parmi les candidats de takalaya
(PLAN-INTELLECT §2.4, pièce 3).

À quoi ça sert : le répondeur par règles vote par les comptes ; quand il se trompe alors que la bonne réponse est parmi les candidats
(25 cas sur 42 erreurs avec candidats, mesuré sur Wikipédia simplifié), elle est au rang 2 à 5. Un réseau qui regarde la question
(son verbe, ses parties, le rôle attendu, le mot interrogatif) et chaque candidat (sa notion, son composé, son compte) peut apprendre
à mieux classer — et à dire « aucun » quand aucun candidat ne convient. Il ne génère rien : il **désigne**.

Ce qu'il voit, par ses plongements (`plongements.py`, calculés depuis takalaya, dimension 128) :
- la question : le vecteur du verbe, le rôle attendu, le mot interrogatif, jusqu'à 4 parties (rôle + vecteur de la notion) ;
- chaque candidat (jusqu'à `CANDIDATS_MAX`, les plus comptés d'abord) : le vecteur de la notion proposée, le vecteur moyen des autres
  parties du composé, log(1 + compte), le nombre de parties, le rang, et si la notion a un vecteur ;
- une case de plus, « aucune réponse ».

L'architecture : un encodeur de question (perceptron), un encodeur de candidat (perceptron), deux couches d'attention où la question
et les candidats se regardent, un score par candidat et pour « aucune » ; un softmax ; l'entropie croisée contre la bonne case.
Taille : ~0,6 M de paramètres pour d = 128. Les plongements de notions ne sont pas appris : ils viennent de la base.

Exemple : « Who can kill the people? » — candidats `earthquake` (×14), `bombing` (×2), `war` (×2) ; la cible est l'indice du candidat
dont la notion est la réponse attendue ; si elle n'y est pas, la case « aucune ».
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import torch
from torch import nn

from intellect.plongements import Plongements

CANDIDATS_MAX = 64
PARTIES_MAX = 4
DIM = 128
INTERROGATIFS = {None: 0, "who": 1, "what": 2, "where": 3, "when": 4, "whom": 5, "which": 6}


@dataclass
class Exemple:
    """Une question encodée : ses tenseurs, et l'indice de la bonne case (`CANDIDATS_MAX` = « aucune »)."""

    question: np.ndarray      # [DIM*(1+PARTIES_MAX) + petits traits]
    roles: np.ndarray         # [1 + PARTIES_MAX] ids de rôle (0 = absent)
    candidats: np.ndarray     # [CANDIDATS_MAX, DIM*2 + 5]
    masque: np.ndarray        # [CANDIDATS_MAX] 1 si le candidat existe
    cible: int
    regle: int                # la case que la règle (vote par comptes) aurait choisie
    noms: list[str]           # les noms des candidats, pour lire


class Encodeur:
    """Transforme une trace (`traces.py`) en `Exemple`, avec les plongements et une table d'ids de rôle."""

    def __init__(self, plongements: Plongements, roles: dict[int, int] | None = None) -> None:
        self.pl = plongements
        self.roles = roles or {}

    def role(self, role_id: int | None) -> int:
        if role_id is None:
            return 0
        if role_id not in self.roles:
            self.roles[role_id] = len(self.roles) + 1
        return self.roles[role_id]

    def vecteur(self, node_id: int | None) -> tuple[np.ndarray, float]:
        v = None if node_id is None else self.pl.vecteur(node_id)
        return (np.zeros(DIM, np.float32), 0.0) if v is None else (v.astype(np.float32), 1.0)

    def encoder(self, trace: dict) -> Exemple | None:
        lecture, candidats = trace.get("lecture"), trace.get("candidats") or []
        if not lecture or not candidats:
            return None
        q_verbe, _ = self.vecteur(lecture["verbe"]["id"])
        parties_vec = [np.zeros(DIM, np.float32)] * PARTIES_MAX
        roles = [self.role(lecture["attendu"]["role_id"])] + [0] * PARTIES_MAX
        for i, p in enumerate(lecture["parties"][:PARTIES_MAX]):
            parties_vec[i], _ = self.vecteur(p["id"])
            roles[1 + i] = self.role(p["role_id"])
        interro = np.zeros(len(INTERROGATIFS), np.float32)
        interro[INTERROGATIFS.get(lecture.get("interrogatif"), 0)] = 1.0
        question = np.concatenate([q_verbe, *parties_vec, interro, [len(lecture["parties"]) / PARTIES_MAX]]).astype(np.float32)
        # les candidats : par compte décroissant, un par notion proposée (les composés qui proposent la même notion s'additionnent)
        par_notion: dict[int, dict] = {}
        for c in candidats:
            if not c["partie"]:
                continue
            d = par_notion.setdefault(c["partie"]["id"], {"nom": c["partie"]["nom"], "compte": 0, "composes": 0, "parties": []})
            d["compte"] += c["compte"]
            d["composes"] += 1
            d["parties"].append(c["rendu"])
        ordre = sorted(par_notion.items(), key=lambda kv: -kv[1]["compte"])[:CANDIDATS_MAX]
        cand = np.zeros((CANDIDATS_MAX, DIM * 2 + 5), np.float32)
        masque = np.zeros(CANDIDATS_MAX, np.float32)
        noms = []
        cible = CANDIDATS_MAX
        attendu = (trace.get("attendu") or "").strip().lower()
        for rang, (node_id, d) in enumerate(ordre):
            v, present = self.vecteur(node_id)
            cand[rang, :DIM] = v
            cand[rang, DIM:2 * DIM] = q_verbe
            cand[rang, 2 * DIM:] = [math.log1p(d["compte"]), math.log1p(d["composes"]), rang / CANDIDATS_MAX, present, 1.0]
            masque[rang] = 1.0
            noms.append(d["nom"])
            if cible == CANDIDATS_MAX and d["nom"] and d["nom"].lower() == attendu:
                cible = rang
        return Exemple(question, np.array(roles, np.int64), cand, masque, cible, 0 if ordre else CANDIDATS_MAX, noms)


class Politique(nn.Module):
    """Le réseau à pointeur : question et candidats encodés, deux couches d'attention, un score par case."""

    def __init__(self, n_roles: int = 64, d: int = DIM, couches: int = 2, tetes: int = 4) -> None:
        super().__init__()
        dim_question = DIM * (1 + PARTIES_MAX) + len(INTERROGATIFS) + 1
        self.roles = nn.Embedding(n_roles, 16)
        self.enc_question = nn.Sequential(nn.Linear(dim_question + 16 * (1 + PARTIES_MAX), d), nn.GELU(), nn.Linear(d, d))
        self.enc_candidat = nn.Sequential(nn.Linear(DIM * 2 + 5, d), nn.GELU(), nn.Linear(d, d))
        self.aucune = nn.Parameter(torch.zeros(1, 1, d))
        couche = nn.TransformerEncoderLayer(d_model=d, nhead=tetes, dim_feedforward=4 * d, dropout=0.1, batch_first=True)
        self.attention = nn.TransformerEncoder(couche, num_layers=couches)
        self.score = nn.Linear(d, 1)

    def forward(self, question: torch.Tensor, roles: torch.Tensor, candidats: torch.Tensor, masque: torch.Tensor) -> torch.Tensor:
        r = self.roles(roles).flatten(1)                                         # [B, 16*(1+P)]
        q = self.enc_question(torch.cat([question, r], dim=1)).unsqueeze(1)       # [B, 1, d]
        c = self.enc_candidat(candidats)                                           # [B, C, d]
        aucune = self.aucune.expand(c.shape[0], 1, -1)
        x = torch.cat([q, c, aucune], dim=1)                                       # [B, 1+C+1, d]
        pad = torch.cat([torch.zeros(masque.shape[0], 1, device=masque.device), 1 - masque, torch.zeros(masque.shape[0], 1, device=masque.device)], dim=1).bool()
        h = self.attention(x, src_key_padding_mask=pad)
        scores = self.score(h[:, 1:, :]).squeeze(-1)                               # [B, C+1] : les candidats puis « aucune »
        return scores.masked_fill(torch.cat([1 - masque, torch.zeros(masque.shape[0], 1, device=masque.device)], dim=1).bool(), -1e9)


def charger_traces(chemin: Path, encodeur: Encodeur, limite: int | None = None) -> list[Exemple]:
    exemples = []
    with open(chemin, encoding="utf-8") as f:
        for n, ligne in enumerate(f):
            if limite and n >= limite:
                break
            ex = encodeur.encoder(json.loads(ligne))
            if ex is not None:
                exemples.append(ex)
    return exemples


def lots(exemples: list[Exemple], taille: int, appareil: str):
    for i in range(0, len(exemples), taille):
        lot = exemples[i:i + taille]
        yield (torch.tensor(np.stack([e.question for e in lot])).to(appareil),
               torch.tensor(np.stack([e.roles for e in lot])).to(appareil),
               torch.tensor(np.stack([e.candidats for e in lot])).to(appareil),
               torch.tensor(np.stack([e.masque for e in lot])).to(appareil),
               torch.tensor([e.cible for e in lot]).to(appareil),
               torch.tensor([e.regle for e in lot]).to(appareil))
