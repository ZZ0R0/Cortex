"""La politique du monde A, première pièce apprise : un réseau à pointeur qui choisit la réponse parmi les candidats de takalaya
(PLAN-INTELLECT §2.4, pièce 3).

À quoi ça sert : le répondeur par règles vote par les comptes ; quand il se trompe alors que la bonne réponse est parmi les candidats
(25 cas sur 42 erreurs avec candidats, mesuré sur Wikipédia simplifié), elle est au rang 2 à 5. Un réseau qui regarde la question
(son verbe, ses parties, le rôle attendu, le mot interrogatif) et chaque candidat (sa notion, son composé, son compte) peut apprendre
à mieux classer — et à dire « aucun » quand aucun candidat ne convient. Il ne génère rien : il **désigne**.

Ce qu'il voit, par ses plongements (`plongements.py`, calculés depuis takalaya, dimension 128) :
- chaque lecture de la question (jusqu'à 4 : `sans_modele.lectures`) : le vecteur du verbe, le rôle attendu, le mot interrogatif,
  jusqu'à 4 parties (rôle + vecteur de la notion) ;
- chaque candidat (jusqu'à `CANDIDATS_MAX`, les plus comptés d'abord) : le vecteur de la notion proposée, le vecteur moyen des autres
  parties du composé, log(1 + compte), le nombre de parties, le rang, et si la notion a un vecteur ;
- chaque candidat porte l'indice de la lecture d'où il vient, et reçoit l'encodage de cette lecture : choisir un candidat, c'est
  aussi choisir une lecture ;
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
LECTURES_MAX = 4
DIM = 128
INTERROGATIFS = {None: 0, "who": 1, "what": 2, "where": 3, "when": 4, "whom": 5, "which": 6}


@dataclass
class Exemple:
    """Une question encodée : ses lectures (jusqu'à `LECTURES_MAX`), ses candidats (toutes lectures confondues, chacun sait de quelle
    lecture il vient), et l'indice de la bonne case (`CANDIDATS_MAX` = « aucune »)."""

    question: np.ndarray      # [LECTURES_MAX, DIM*(1+PARTIES_MAX) + petits traits] : une ligne par lecture
    roles: np.ndarray         # [LECTURES_MAX, 1 + PARTIES_MAX] ids de rôle (0 = absent)
    masque_lectures: np.ndarray  # [LECTURES_MAX] 1 si la lecture existe
    candidats: np.ndarray     # [CANDIDATS_MAX, DIM*2 + 6]
    lecture_de: np.ndarray    # [CANDIDATS_MAX] l'indice de la lecture d'où vient chaque candidat
    masque: np.ndarray        # [CANDIDATS_MAX] 1 si le candidat existe
    cible: int
    regle: int                # la case que la règle (le vote par comptes de la première lecture qui en a) aurait choisie
    noms: list[str]           # les noms des candidats, pour lire
    justes: np.ndarray        # [CANDIDATS_MAX + 1] 1 pour chaque case dont le candidat EST la réponse attendue (la même notion peut
                              # revenir dans plusieurs lectures : plusieurs cases justes) ; la case « aucune » vaut 1 si aucune ne l'est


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

    def encoder_lecture(self, lecture: dict) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Une lecture → (ses traits, ses ids de rôle, le vecteur de son verbe)."""
        q_verbe, _ = self.vecteur(lecture["verbe"]["id"])
        parties_vec = [np.zeros(DIM, np.float32)] * PARTIES_MAX
        roles = [self.role(lecture["attendu"]["role_id"])] + [0] * PARTIES_MAX
        for i, p in enumerate(lecture["parties"][:PARTIES_MAX]):
            parties_vec[i], _ = self.vecteur(p["id"])
            roles[1 + i] = self.role(p["role_id"])
        interro = np.zeros(len(INTERROGATIFS), np.float32)
        interro[INTERROGATIFS.get(lecture.get("interrogatif"), 0)] = 1.0
        question = np.concatenate([q_verbe, *parties_vec, interro, [len(lecture["parties"]) / PARTIES_MAX]]).astype(np.float32)
        return question, np.array(roles, np.int64), q_verbe

    def encoder(self, trace: dict) -> Exemple | None:
        """Une trace (ancien format : `lecture` + `candidats` ; nouveau : `lectures`) → un `Exemple`, ou rien si aucun candidat."""
        lectures = trace.get("lectures") or ([{**trace["lecture"], "candidats": trace.get("candidats") or []}] if trace.get("lecture") else [])
        lectures = [l for l in lectures if l.get("candidats")][:LECTURES_MAX]
        if not lectures:
            return None
        questions = np.zeros((LECTURES_MAX, DIM * (1 + PARTIES_MAX) + len(INTERROGATIFS) + 1), np.float32)
        roles = np.zeros((LECTURES_MAX, 1 + PARTIES_MAX), np.int64)
        masque_lectures = np.zeros(LECTURES_MAX, np.float32)
        verbes = []
        for i, lecture in enumerate(lectures):
            questions[i], roles[i], v = self.encoder_lecture(lecture)
            masque_lectures[i] = 1.0
            verbes.append(v)
        # les candidats : par lecture, un par notion proposée (les composés qui proposent la même notion s'additionnent), par compte
        # décroissant, puis toutes les lectures à la suite (la première d'abord), coupés à CANDIDATS_MAX
        rangs: list[tuple[int, int, dict]] = []
        for i, lecture in enumerate(lectures):
            par_notion: dict[int, dict] = {}
            for c in lecture["candidats"]:
                if not c["partie"]:
                    continue
                d = par_notion.setdefault(c["partie"]["id"], {"nom": c["partie"]["nom"], "compte": 0, "composes": 0, "id": c["partie"]["id"]})
                d["compte"] += c["compte"]
                d["composes"] += 1
            for rang, d in enumerate(sorted(par_notion.values(), key=lambda d: -d["compte"])):
                rangs.append((i, rang, d))
        rangs = rangs[:CANDIDATS_MAX]
        cand = np.zeros((CANDIDATS_MAX, DIM * 2 + 6), np.float32)
        lecture_de = np.zeros(CANDIDATS_MAX, np.int64)
        masque = np.zeros(CANDIDATS_MAX, np.float32)
        noms = []
        cible = CANDIDATS_MAX
        regle = CANDIDATS_MAX
        justes = np.zeros(CANDIDATS_MAX + 1, np.float32)
        attendu = (trace.get("attendu") or "").strip().lower()
        for k, (i, rang, d) in enumerate(rangs):
            v, present = self.vecteur(d["id"])
            cand[k, :DIM] = v
            cand[k, DIM:2 * DIM] = verbes[i]
            cand[k, 2 * DIM:] = [math.log1p(d["compte"]), math.log1p(d["composes"]), rang / CANDIDATS_MAX, present, 1.0, i / LECTURES_MAX]
            lecture_de[k] = i
            masque[k] = 1.0
            noms.append(d["nom"])
            if regle == CANDIDATS_MAX and rang == 0:
                regle = k                                   # la règle : le plus compté de la première lecture qui a des candidats
            if d["nom"] and d["nom"].lower() == attendu:
                justes[k] = 1.0                             # toutes les cases justes, pour la perte « récompense »
                if cible == CANDIDATS_MAX:
                    cible = k                               # la première, pour l'imitation
        if cible == CANDIDATS_MAX:
            justes[CANDIDATS_MAX] = 1.0
        return Exemple(questions, roles, masque_lectures, cand, lecture_de, masque, cible, regle, noms, justes)


class Politique(nn.Module):
    """Le réseau à pointeur : chaque lecture encodée, chaque candidat encodé et augmenté de l'encodage de sa lecture, deux couches
    d'attention sur [lectures, candidats, « aucune »], un score par candidat et pour « aucune »."""

    def __init__(self, n_roles: int = 64, d: int = DIM, couches: int = 2, tetes: int = 4) -> None:
        super().__init__()
        dim_question = DIM * (1 + PARTIES_MAX) + len(INTERROGATIFS) + 1
        self.roles = nn.Embedding(n_roles, 16)
        self.enc_question = nn.Sequential(nn.Linear(dim_question + 16 * (1 + PARTIES_MAX), d), nn.GELU(), nn.Linear(d, d))
        self.enc_candidat = nn.Sequential(nn.Linear(DIM * 2 + 6, d), nn.GELU(), nn.Linear(d, d))
        self.aucune = nn.Parameter(torch.zeros(1, 1, d))
        couche = nn.TransformerEncoderLayer(d_model=d, nhead=tetes, dim_feedforward=4 * d, dropout=0.1, batch_first=True)
        self.attention = nn.TransformerEncoder(couche, num_layers=couches)
        self.score = nn.Linear(d, 1)

    def forward(self, question: torch.Tensor, roles: torch.Tensor, masque_lectures: torch.Tensor, candidats: torch.Tensor,
                lecture_de: torch.Tensor, masque: torch.Tensor) -> torch.Tensor:
        b = question.shape[0]
        r = self.roles(roles).flatten(2)                                                 # [B, L, 16*(1+P)]
        q = self.enc_question(torch.cat([question, r], dim=2))                           # [B, L, d]
        q_des_candidats = torch.gather(q, 1, lecture_de.unsqueeze(-1).expand(-1, -1, q.shape[-1]))   # [B, C, d]
        c = self.enc_candidat(candidats) + q_des_candidats                                # [B, C, d]
        aucune = self.aucune.expand(b, 1, -1)
        x = torch.cat([q, c, aucune], dim=1)                                              # [B, L+C+1, d]
        zeros = torch.zeros(b, 1, device=masque.device)
        pad = torch.cat([1 - masque_lectures, 1 - masque, zeros], dim=1).bool()
        h = self.attention(x, src_key_padding_mask=pad)
        scores = self.score(h[:, q.shape[1]:, :]).squeeze(-1)                              # [B, C+1]
        return scores.masked_fill(torch.cat([1 - masque, zeros], dim=1).bool(), -1e9)


def charger_traces(chemin: Path, encodeur: Encodeur, limite: int | None = None) -> tuple[list[Exemple], int]:
    """Les exemples encodés, et le nombre total de traces lues (celles sans aucun candidat n'ont pas d'exemple : ni la règle ni la
    politique ne peuvent y répondre ; elles comptent comme fausses dans le taux global)."""
    exemples = []
    total = 0
    with open(chemin, encoding="utf-8") as f:
        for n, ligne in enumerate(f):
            if limite and n >= limite:
                break
            total += 1
            ex = encodeur.encoder(json.loads(ligne))
            if ex is not None:
                exemples.append(ex)
    return exemples, total


def lots(exemples: list[Exemple], taille: int, appareil: str):
    """Les exemples par lots de tenseurs : (question, roles, masque_lectures, candidats, lecture_de, masque, cible, regle, justes)."""
    for i in range(0, len(exemples), taille):
        lot = exemples[i:i + taille]
        yield (torch.tensor(np.stack([e.question for e in lot])).to(appareil),
               torch.tensor(np.stack([e.roles for e in lot])).to(appareil),
               torch.tensor(np.stack([e.masque_lectures for e in lot])).to(appareil),
               torch.tensor(np.stack([e.candidats for e in lot])).to(appareil),
               torch.tensor(np.stack([e.lecture_de for e in lot])).to(appareil),
               torch.tensor(np.stack([e.masque for e in lot])).to(appareil),
               torch.tensor([e.cible for e in lot]).to(appareil),
               torch.tensor([e.regle for e in lot]).to(appareil),
               torch.tensor(np.stack([e.justes for e in lot])).to(appareil))


def perte_recompense(scores: torch.Tensor, justes: torch.Tensor) -> torch.Tensor:
    """La perte du renforcement sans échantillonnage : moins le log de la probabilité totale des cases justes, en moyenne sur le lot.

    À quoi ça sert : la réponse d'une question générée est connue par construction, donc la récompense d'une case (1 si son candidat
    est la réponse attendue, 0 sinon) est connue pour TOUTES les cases à la fois. L'espérance de la récompense sous la politique est
    exactement la somme des probabilités des cases justes ; maximiser son logarithme, c'est REINFORCE avec récompense 1/0 sans tirer
    au sort — le gradient est exact, pas estimé.

    Exemple : trois cases, scores [1, 1, 1] (probabilités 1/3 chacune), cases justes [1, 1, 0] : probabilité totale juste 2/3, perte
    -log(2/3) = 0,405. Si toute la masse est sur les cases justes, la perte est 0. Avec une seule case juste, c'est l'entropie croisée.

    Ce qu'elle fait : log Σ_justes exp(score) - log Σ_toutes exp(score), par exemple, puis la moyenne négative. Les cases non justes
    sont mises à -1e9 (comme les cases vides) avant le premier logsumexp. Un exemple sans aucune case juste (ligne de `justes` nulle)
    donnerait -1e9 - lse : l'appelant écarte ces exemples avant d'appeler (c'est le cas `--sans-refus`)."""
    log_total = torch.logsumexp(scores, dim=1)
    log_justes = torch.logsumexp(scores.masked_fill(justes == 0, -1e9), dim=1)
    return (log_total - log_justes).mean()
