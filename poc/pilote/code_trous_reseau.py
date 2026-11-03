"""PLAN-FUSION F4 : le réseau du pilote à graphe sur les trous, son entraînement par imitation, son inférence décision par décision.

À quoi ça sert : `code_trous.py` fait d'un trou trois pas (squelette, feuilles visibles, copie), chacun un calque de travail (lignes de
nœuds, arêtes réelles) et une suite de décisions à candidats. Le réseau (`PiloteTrous`) : (1) plonge chaque ligne (genre, type, rôle,
attribut, rang, profondeur, nombre de parties, drapeaux, jetons du nom et du texte) ; (2) propage k tours sur les arêtes
(`code_graphe.Propagation`, attention par rôle d'arête) ; (3) décode les décisions l'une après l'autre (un décodeur causal qui lit le
calque par attention croisée) : l'entrée d'une décision est son genre (type, attr, enfant, feuille, copie), son contexte (le rôle à remplir,
la clé de la feuille…), le vecteur propagé du nœud qu'elle concerne, et le vecteur du candidat choisi à la décision d'avant ; (4) note
chaque candidat par produit scalaire requête · vecteur du candidat — le vecteur d'un candidat est le vecteur propagé du nœud qu'il désigne
(une définition visible, la feuille d'un sous-arbre à copier) ou le plongement de son symbole (un type, un rôle, FIN, ⟨ailleurs⟩, ⟨texte⟩).
Aucune sortie n'a la taille d'un vocabulaire : un candidat de plus est un vecteur de plus, pas un paramètre de plus.

Exemple : `r = construire(len(vocabulaire), jetons, roles_d_arete, "g2m")` ; `perte, bilan = r.perte(assembler(pas, appareil))` ;
`d = Decodeur(r, lignes, aretes)` ; `k = d.choisir(sorte, contexte, noeud, candidats)` → l'indice du candidat retenu.

Entraînement : `cd poc && ./lancer.sh --fils-libres ../.venv/bin/python -m pilote.code_trous_reseau --taille g2m --epoques 8`.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import time
from pathlib import Path

import numpy as np
import torch
from torch import nn

from pilote.code_graphe import Propagation
from pilote.code_trous import (C_ATTR, C_DRAP, C_GENRE, C_NOM, C_PARTIES, C_PROF, C_RANG, C_ROLE, C_TEXTE, C_TYPE, DOSSIER, DRAPEAUX, GENRES,
                               LARGEUR, PARTIES_MAX, PROF_MAX, RANG_MAX)

MODELES = DOSSIER.parent.parent.parent / "modeles"
RANGS = RANG_MAX + 1
POSITIONS = 160
CONFIGURATIONS = {
    "g04m": {"d": 48, "tours": 3, "couches_decodeur": 1, "tetes": 4},
    "g1m": {"d": 96, "tours": 3, "couches_decodeur": 1, "tetes": 4},
    "g2m": {"d": 128, "tours": 3, "couches_decodeur": 2, "tetes": 4},
    "g8m": {"d": 256, "tours": 3, "couches_decodeur": 3, "tetes": 8},           # P3-b
    "g30m": {"d": 512, "tours": 3, "couches_decodeur": 4, "tetes": 8},          # P3-b
}


class Lignes(nn.Module):
    """Une ligne (`code_trous.CalqueDeTrou._ligne`) en vecteur : somme des plongements du genre, des trois symboles (type, rôle, attribut,
    chacun avec le vecteur de sa place), du rang, de la profondeur, du nombre de parties, des drapeaux, de la moyenne des jetons du nom
    et de celle des jetons du texte ; puis une normalisation."""

    def __init__(self, symboles: int, jetons: int, d: int, genres: int = GENRES):
        super().__init__()
        self.genre = nn.Embedding(genres, d)
        self.sym = nn.Embedding(symboles, d, padding_idx=0)
        self.place = nn.Parameter(torch.zeros(3, d))
        self.rang = nn.Embedding(RANGS, d)
        self.prof = nn.Embedding(PROF_MAX + 1, d)
        self.parties = nn.Embedding(PARTIES_MAX + 1, d)
        self.drap = nn.Linear(DRAPEAUX, d, bias=False)
        self.jeton = nn.Embedding(jetons, d, padding_idx=0)
        self.nom = nn.Linear(d, d, bias=False)
        self.texte = nn.Linear(d, d, bias=False)
        self.norme = nn.LayerNorm(d)
        self.register_buffer("bits", 2 ** torch.arange(DRAPEAUX), persistent=False)

    def moyenne(self, ids: torch.Tensor) -> torch.Tensor:
        e = self.jeton(ids)
        n = (ids > 0).sum(-1, keepdim=True).clamp(min=1)
        return e.sum(-2) / n

    def forward(self, lignes: torch.Tensor) -> torch.Tensor:
        lignes = lignes.long()
        sym = torch.stack([lignes[..., C_TYPE], lignes[..., C_ROLE], lignes[..., C_ATTR]], -1)
        x = self.genre(lignes[..., C_GENRE])
        x = x + (self.sym(sym) + (sym > 0).unsqueeze(-1) * self.place).sum(-2)
        x = x + self.rang(lignes[..., C_RANG].clamp(0, RANGS - 1)) + self.prof(lignes[..., C_PROF].clamp(0, PROF_MAX)) + self.parties(lignes[..., C_PARTIES].clamp(0, PARTIES_MAX))
        bits = ((lignes[..., C_DRAP].unsqueeze(-1) & self.bits) > 0).float()
        x = x + self.drap(bits)
        x = x + self.nom(self.moyenne(lignes[..., C_NOM])) + self.texte(self.moyenne(lignes[..., C_TEXTE]))
        return self.norme(x)


class PiloteTrous(nn.Module):
    def __init__(self, symboles: int, jetons: int, roles_d_arete: int, d: int = 128, tours: int = 3, couches_decodeur: int = 2, tetes: int = 4,
                 abandon: float = 0.0, genres: int = GENRES):
        super().__init__()
        self.config = {"symboles": symboles, "jetons": jetons, "roles_d_arete": roles_d_arete, "d": d, "tours": tours,
                       "couches_decodeur": couches_decodeur, "tetes": tetes, "abandon": abandon}
        if genres != GENRES:                      # P3-b : un genre de nœud de plus (les formes) ; les modèles de F4 gardent leur config
            self.config["genres"] = genres
        self.d = d
        self.lignes = Lignes(symboles, jetons, d, genres)
        self.cls = nn.Parameter(torch.randn(d) * 0.02)
        self.SOI, self.RESUME = roles_d_arete, roles_d_arete + 1
        self.tours = nn.ModuleList([Propagation(d, roles_d_arete + 2, tetes) for _ in range(tours)])
        self.fin_encodeur = nn.LayerNorm(d)
        self.noeud = nn.Linear(d, d, bias=False)
        self.position = nn.Embedding(POSITIONS, d)
        self.rang = nn.Embedding(RANGS, d)
        self.debut = nn.Parameter(torch.randn(d) * 0.02)
        couche_d = nn.TransformerDecoderLayer(d, tetes, 4 * d, abandon, batch_first=True, norm_first=True, activation="gelu")
        self.decodeur = nn.TransformerDecoder(couche_d, couches_decodeur)
        self.fin_decodeur = nn.LayerNorm(d)
        self.requete = nn.Linear(d, d)
        self.cle = nn.Linear(d, d)
        self.candidat = nn.Sequential(nn.LayerNorm(d), nn.Linear(d, d))

    # ── l'encodeur : propagation sur le calque ──
    def arcs_complets(self, aretes: torch.Tensor, masque: torch.Tensor):
        B, N = masque.shape
        dev = masque.device
        pleins = torch.cat([torch.ones_like(masque[:, :1]), masque], 1).reshape(-1)
        idx = torch.arange(B * (1 + N), device=dev)[pleins]
        lots = idx // (1 + N)
        noeuds = idx[idx % (1 + N) > 0]
        src = torch.cat([aretes[:, 0], idx, noeuds])
        dst = torch.cat([aretes[:, 1], idx, lots[idx % (1 + N) > 0] * (1 + N)])
        role = torch.cat([aretes[:, 2], torch.full_like(idx, self.SOI), torch.full_like(noeuds, self.RESUME)])
        rang = torch.cat([aretes[:, 3], torch.zeros_like(idx), torch.zeros_like(noeuds)])
        return src, dst, role.clamp(max=self.RESUME), rang.clamp(0, RANGS - 1)

    def encoder(self, lignes: torch.Tensor, masque: torch.Tensor, aretes: torch.Tensor) -> torch.Tensor:
        """lignes [B, N, L], masque [B, N], aretes [M, 4] (indices globaux dans B × (1 + N), le résumé en 0 de chaque lot) → H [B, 1 + N, d]."""
        B, N = masque.shape
        x = self.lignes(lignes)
        x = torch.cat([self.cls.expand(B, 1, -1), x], 1).reshape(B * (1 + N), -1)
        src, dst, role, rang = self.arcs_complets(aretes.long(), masque)
        for tour in self.tours:
            x = tour(x, src, dst, role, rang)
        return self.fin_encodeur(x).reshape(B, 1 + N, -1)

    # ── les candidats et le décodeur ──
    def vecteurs_des_candidats(self, Hplat: torch.Tensor, cands: torch.Tensor) -> torch.Tensor:
        """cands [C, 3] (ligne globale dans Hplat ou −1, symbole, rang) → [C, d]."""
        ligne, sym, rang = cands.long().unbind(-1)
        v = self.lignes.sym(sym) + self.rang(rang.clamp(0, RANGS - 1))
        v = v + (ligne >= 0).unsqueeze(-1) * Hplat[ligne.clamp(min=0)]
        return self.candidat(v)

    def entrees(self, Hplat: torch.Tensor, sortes: torch.Tensor, contextes: torch.Tensor, noeuds: torch.Tensor, precedents: torch.Tensor) -> torch.Tensor:
        """sortes, contextes, noeuds [B, D] (noeuds : ligne globale ou −1) ; precedents [B, D, d] → [B, D, d]."""
        D = sortes.shape[1]
        pos = torch.arange(D, device=sortes.device).clamp(max=POSITIONS - 1)
        x = self.lignes.sym(sortes) + self.lignes.sym(contextes) + precedents + self.position(pos)
        return x + (noeuds >= 0).unsqueeze(-1) * self.noeud(Hplat[noeuds.clamp(min=0)])

    def decoder(self, x: torch.Tensor, H: torch.Tensor, masque_h: torch.Tensor, masque_d: torch.Tensor) -> torch.Tensor:
        D = x.shape[1]
        causal = torch.triu(torch.ones(D, D, dtype=torch.bool, device=x.device), 1)
        y = self.decodeur(x, H, tgt_mask=causal, tgt_key_padding_mask=~masque_d, memory_key_padding_mask=~masque_h)
        return self.requete(self.fin_decodeur(y))

    def scores_du_lot(self, lot: dict) -> tuple[torch.Tensor, torch.Tensor]:
        H = self.encoder(lot["lignes"], lot["masque"], lot["aretes"])
        B, N1, d = H.shape
        Hplat = H.reshape(B * N1, d)
        masque_h = torch.cat([torch.ones_like(lot["masque"][:, :1]), lot["masque"]], 1)
        V = self.vecteurs_des_candidats(Hplat, lot["candidats"])
        B, D = lot["sortes"].shape
        choisis = torch.zeros(B, D, d, device=H.device, dtype=V.dtype)
        choisis[:, 0] = self.debut
        if D > 1:
            prec = V[lot["choisi"][:, :-1].clamp(min=0)] * (lot["choisi"][:, :-1] >= 0).unsqueeze(-1)
            choisis[:, 1:] = prec
        x = self.entrees(Hplat, lot["sortes"], lot["contextes"], lot["noeuds"], choisis)
        Q = self.decoder(x, H, masque_h, lot["masque_d"])
        g = lot["groupe"]
        scores = (Q.reshape(B * D, -1)[g] * self.cle(V)).sum(-1) / math.sqrt(d)
        return scores, H

    def perte(self, lot: dict) -> tuple[torch.Tensor, dict]:
        """−log de la probabilité totale des candidats justes, par décision ; bilan : décisions et pas justes."""
        scores, H = self.scores_du_lot(lot)
        g = lot["groupe"]
        B, D = lot["sortes"].shape
        G = B * D
        plus_haut = torch.full((G,), -1e9, device=H.device, dtype=scores.dtype).scatter_reduce(0, g, scores, "amax")
        e = torch.exp(scores - plus_haut[g])
        tous = torch.zeros(G, device=H.device, dtype=scores.dtype).index_add(0, g, e)
        bons = torch.zeros(G, device=H.device, dtype=scores.dtype).index_add(0, g, e * lot["cible"])
        actives = lot["masque_d"].reshape(-1)
        perte = (torch.log(tous[actives]) - torch.log(bons[actives].clamp(min=1e-30))).mean()
        with torch.no_grad():
            pris = (scores >= plus_haut[g]) & (lot["cible"] > 0)
            juste = torch.zeros(G, device=H.device).index_add(0, g, pris.float()) > 0
            juste_d = juste.reshape(B, D) | ~lot["masque_d"]
            bilan = {"décisions": int(actives.sum()), "décisions justes": int(juste[actives].sum()), "pas": B, "pas justes": int(juste_d.all(1).sum())}
        return perte, bilan


def construire(symboles: int, jetons: int, roles_d_arete: int, taille: str = "g2m", tours: int | None = None, genres: int = GENRES) -> PiloteTrous:
    c = dict(CONFIGURATIONS[taille])
    if tours is not None:
        c["tours"] = tours
    return PiloteTrous(symboles, jetons, roles_d_arete, genres=genres, **c)


def parametres(r: nn.Module) -> int:
    return sum(p.numel() for p in r.parameters())


# ═══════════════════════════════ les démonstrations compactes → les lots ═══════════════════════════════

class Demonstrations:
    """Les fichiers `.npz` d'un côté (`code_trous.compacter`) ouverts l'un après l'autre : `pas(k)` → le pas k d'un fichier chargé ;
    `iterer(lot, melanger)` → des listes de pas prêtes pour `assembler`. Un fichier à la fois en mémoire (100 000 trous ≈ 4 Go en tout)."""

    def __init__(self, fichiers: list[Path]):
        self.fichiers = [Path(f) for f in fichiers]
        self.tailles = []
        for f in self.fichiers:
            with np.load(f) as z:
                self.tailles.append(len(z["phases"]))
        self.total = sum(self.tailles)
        self._courant = None
        self._z = None

    def charger(self, k: int) -> dict:
        if self._courant != k:
            self._z = dict(np.load(self.fichiers[k]))
            self._courant = k
        return self._z

    @staticmethod
    def pas(z: dict, i: int) -> dict:
        l0, l1 = z["d_lignes"][i], z["d_lignes"][i + 1]
        a0, a1 = z["d_aretes"][i], z["d_aretes"][i + 1]
        d0, d1 = z["d_decisions"][i], z["d_decisions"][i + 1]
        decisions = []
        for j in range(d0, d1):
            c0, c1 = z["d_candidats"][j], z["d_candidats"][j + 1]
            decisions.append((z["decisions"][j], z["candidats"][c0:c1]))
        return {"lignes": z["lignes"][l0:l1], "aretes": z["aretes"][a0:a1], "decisions": decisions, "phase": int(z["phases"][i]),
                "trou": int(z["trous"][i])}

    def iterer(self, lot: int, melanger: bool = True, hasard: random.Random | None = None, max_pas: int | None = None):
        hasard = hasard or random.Random(0)
        ordre_f = list(range(len(self.fichiers)))
        if melanger:
            hasard.shuffle(ordre_f)
        vus = 0
        for k in ordre_f:
            z = self.charger(k)
            idx = list(range(self.tailles[k]))
            if melanger:
                hasard.shuffle(idx)
            for i in range(0, len(idx), lot):
                yield [self.pas(z, j) for j in idx[i:i + lot]]
                vus += len(idx[i:i + lot])
                if max_pas is not None and vus >= max_pas:
                    return


def assembler(pas: list[dict], appareil, roles_max: int) -> dict:
    """Un lot : lignes complétées [B, N, L], masque, arêtes en indices globaux (b × (1 + N) + 1 + indice), décisions (sorte, contexte, nœud
    global ou −1) [B, D], candidats [C, 3] (ligne globale ou −1, symbole, rang), groupe = b × D + j, cible (justes), choisi (le premier
    juste, pour forcer la décision d'avant)."""
    B = len(pas)
    N = max(p["lignes"].shape[0] for p in pas)
    D = max(len(p["decisions"]) for p in pas)
    lignes = np.zeros((B, N, LARGEUR), dtype=np.int64)
    masque = np.zeros((B, N), dtype=bool)
    sortes = np.zeros((B, D), dtype=np.int64)
    contextes = np.zeros((B, D), dtype=np.int64)
    noeuds = np.full((B, D), -1, dtype=np.int64)
    masque_d = np.zeros((B, D), dtype=bool)
    choisi = np.full((B, D), -1, dtype=np.int64)
    cands, groupe, cible, aretes = [], [], [], []
    n = 0
    for b, p in enumerate(pas):
        e = p["lignes"].shape[0]
        lignes[b, :e] = p["lignes"]
        masque[b, :e] = True
        base = b * (1 + N) + 1
        a = p["aretes"]
        if len(a):
            a = a.astype(np.int64).copy()
            a[:, :2] += base
            a[:, 2] = np.minimum(a[:, 2], roles_max)
            aretes.append(a)
        for j, (d, c) in enumerate(p["decisions"]):
            sortes[b, j], contextes[b, j], masque_d[b, j] = d[0], d[1], True
            noeuds[b, j] = base + d[2] if d[2] >= 0 else -1
            c = np.asarray(c, dtype=np.int64)
            k = c.shape[0]
            lig = np.where(c[:, 0] >= 0, c[:, 0] + base, -1)
            cands.append(np.stack([lig, c[:, 1], c[:, 2]], 1))
            groupe.append(np.full(k, b * D + j))
            cible.append(c[:, 3].astype(np.float32))
            justes = np.flatnonzero(c[:, 3])
            choisi[b, j] = n + (int(justes[0]) if len(justes) else 0)
            n += k
    t = lambda x, dtype=torch.long: torch.as_tensor(x, dtype=dtype).to(appareil, non_blocking=True)  # noqa: E731
    return {"lignes": t(lignes), "masque": t(masque, torch.bool),
            "aretes": t(np.concatenate(aretes) if aretes else np.zeros((0, 4), np.int64)),
            "sortes": t(sortes), "contextes": t(contextes), "noeuds": t(noeuds), "masque_d": t(masque_d, torch.bool), "choisi": t(choisi),
            "candidats": t(np.concatenate(cands)), "groupe": t(np.concatenate(groupe)), "cible": t(np.concatenate(cible), torch.float32)}


@torch.no_grad()
def evaluer(reseau: PiloteTrous, demos: Demonstrations, appareil, roles_max: int, lot: int = 64, max_pas: int | None = None) -> dict:
    """L'imitation sur des démonstrations (décisions d'avant forcées) : décisions justes et pas justes, par phase."""
    reseau.eval()
    total = {"décisions": 0, "décisions justes": 0, "pas": 0, "pas justes": 0}
    par_phase = {1: [0, 0], 2: [0, 0], 3: [0, 0]}
    for pas in demos.iterer(lot, melanger=False, max_pas=max_pas):
        l = assembler(pas, appareil, roles_max)
        _, bilan = reseau.perte(l)
        for k in total:
            total[k] += bilan[k]
        scores, H = reseau.scores_du_lot(l)
        g = l["groupe"]
        B, D = l["sortes"].shape
        plus_haut = torch.full((B * D,), -1e9, device=H.device).scatter_reduce(0, g, scores, "amax")
        pris = (scores >= plus_haut[g]) & (l["cible"] > 0)
        juste = (torch.zeros(B * D, device=H.device).index_add(0, g, pris.float()) > 0).reshape(B, D) | ~l["masque_d"]
        ok = juste.all(1).cpu().numpy()
        for b, p in enumerate(pas):
            par_phase[p["phase"]][0] += 1
            par_phase[p["phase"]][1] += int(ok[b])
    reseau.train()
    sortie = {"décisions justes %": round(100 * total["décisions justes"] / max(1, total["décisions"]), 3),
              "pas justes %": round(100 * total["pas justes"] / max(1, total["pas"]), 3), **total}
    for ph, (n, j) in par_phase.items():
        sortie[f"pas {ph} justes %"] = round(100 * j / n, 2) if n else None
    return sortie


# ═══════════════════════════════ l'inférence décision par décision ═══════════════════════════════

class Decodeur:
    """Un calque encodé une fois (H), puis les décisions prises l'une après l'autre : `choisir(sorte, contexte, noeud, candidats)` → indice
    du candidat retenu (argmax). Le décodeur causal est rejoué sur la suite des décisions prises (une trentaine au plus : négligeable)."""

    def __init__(self, reseau: PiloteTrous, lignes: np.ndarray, aretes: np.ndarray, roles_max: int, appareil="cpu"):
        self.r = reseau
        self.appareil = appareil
        with torch.inference_mode():
            l = torch.as_tensor(lignes, dtype=torch.long, device=appareil).unsqueeze(0)
            m = torch.ones(1, lignes.shape[0], dtype=torch.bool, device=appareil)
            a = torch.as_tensor(aretes.astype(np.int64), device=appareil) if len(aretes) else torch.zeros((0, 4), dtype=torch.long, device=appareil)
            if len(aretes):
                a = a.clone()
                a[:, :2] += 1
                a[:, 2] = a[:, 2].clamp(max=roles_max)
            self.H = reseau.encoder(l, m, a)                       # [1, 1 + T, d]
            self.Hplat = self.H[0]
        self.sortes: list[int] = []
        self.contextes: list[int] = []
        self.noeuds: list[int] = []
        self.precedents: list[torch.Tensor] = []
        self.masque_h = torch.ones(1, self.H.shape[1], dtype=torch.bool, device=appareil)

    @torch.inference_mode()
    def scores(self, sorte: int, contexte: int, noeud: int, candidats: list[tuple[int, int, int]]) -> tuple[np.ndarray, torch.Tensor]:
        r, dev = self.r, self.appareil
        self.sortes.append(sorte)
        self.contextes.append(contexte)
        self.noeuds.append(noeud + 1 if noeud >= 0 else -1)
        D = len(self.sortes)
        prec = torch.stack([r.debut] + self.precedents[:D - 1]).unsqueeze(0)
        x = r.entrees(self.Hplat, torch.tensor([self.sortes], device=dev), torch.tensor([self.contextes], device=dev),
                      torch.tensor([self.noeuds], device=dev), prec)
        Q = r.decoder(x, self.H, self.masque_h, torch.ones(1, D, dtype=torch.bool, device=dev))[0, -1]
        c = torch.tensor([(l + 1 if l >= 0 else -1, s, g) for l, s, g in candidats], dtype=torch.long, device=dev)
        V = r.vecteurs_des_candidats(self.Hplat, c)
        s = (r.cle(V) @ Q) / math.sqrt(r.d)
        return s.cpu().numpy(), V

    def choisir(self, sorte: int, contexte: int, noeud: int, candidats: list[tuple[int, int, int]]) -> int:
        s, V = self.scores(sorte, contexte, noeud, candidats)
        k = int(np.argmax(s))
        self.precedents.append(V[k])
        return k


def charger_modele(chemin: Path, appareil="cpu") -> tuple[PiloteTrous, dict]:
    d = torch.load(chemin, map_location="cpu", weights_only=False)
    r = PiloteTrous(**d["config"])
    r.load_state_dict(d["état"])
    r.to(appareil).eval()
    return r, d


# ═══════════════════════════════ l'entraînement ═══════════════════════════════

def main() -> None:
    p = argparse.ArgumentParser(description="l'imitation du pilote à graphe sur les trous")
    p.add_argument("--taille", default="g2m")
    p.add_argument("--epoques", type=int, default=8)
    p.add_argument("--lot", type=int, default=64)
    p.add_argument("--taux", type=float, default=1e-3)
    p.add_argument("--graine", type=int, default=0)
    p.add_argument("--tours", type=int, default=None)
    p.add_argument("--part-carte", type=float, default=0.4)
    p.add_argument("--dossier", type=Path, default=DOSSIER)
    p.add_argument("--train", default="train", help="préfixe des fichiers de démonstrations d'entraînement")
    p.add_argument("--dev", default="dev")
    p.add_argument("--nom", default=None)
    p.add_argument("--max-pas-dev", type=int, default=None)
    p.add_argument("--appareil", default=None)
    p.add_argument("--sauver-chaque-epoque", action="store_true",
                   help="P3-d : écrit aussi `<nom>-e<k>.pt` à la fin de chaque époque (pour mesurer la courbe des époques en boucle fermée)")
    a = p.parse_args()
    random.seed(a.graine)
    np.random.seed(a.graine)
    torch.manual_seed(a.graine)
    appareil = torch.device(a.appareil or ("cuda" if torch.cuda.is_available() else "cpu"))
    if appareil.type == "cuda":
        torch.cuda.set_per_process_memory_fraction(a.part_carte)
    voc = json.loads((a.dossier / "vocabulaire.json").read_text(encoding="utf-8"))
    roles = ["<inconnu>"] + [s for s in voc["symboles"] if s.startswith("arête:")]
    # plusieurs préfixes séparés par des virgules (P3-d : `train-[a-l]s,train-p[0-9][0-9]s`)
    train = Demonstrations(sorted({f for motif in a.train.split(",") for f in a.dossier.glob(f"{motif}-*.npz")}))
    dev = Demonstrations(sorted(a.dossier.glob(f"{a.dev}-*.npz")))
    reseau = construire(len(voc["symboles"]), voc["jetons"], len(roles), a.taille, a.tours, voc.get("genres", GENRES)).to(appareil)
    nom = a.nom or f"pilote-trous-{a.taille}"
    print(f"{train.total} pas d'entraînement ({len(train.fichiers)} fichiers), {dev.total} de dev ; {parametres(reseau):,} paramètres ; {appareil}", flush=True)
    optimiseur = torch.optim.AdamW(reseau.parameters(), lr=a.taux, weight_decay=0.01)
    pas_total = a.epoques * math.ceil(train.total / a.lot)
    echauffement = min(500, pas_total // 10)
    planif = torch.optim.lr_scheduler.LambdaLR(optimiseur, lambda s: min(1, (s + 1) / echauffement) * 0.5 * (1 + math.cos(math.pi * min(1, s / pas_total))))
    journal = {"taille": a.taille, "paramètres": parametres(reseau), "pas d'entraînement": train.total, "pas de dev": dev.total, "époques": [],
               "config": reseau.config, "dossier": str(a.dossier)}
    meilleur = -1.0
    hasard = random.Random(a.graine)
    roles_max = len(roles) - 1
    debut_total = time.perf_counter()
    for epoque in range(a.epoques):
        t0 = time.perf_counter()
        pertes, bilan_train = [], {"décisions": 0, "décisions justes": 0}
        for pas in train.iterer(a.lot, melanger=True, hasard=hasard):
            lot = assembler(pas, appareil, roles_max)
            perte, bilan = reseau.perte(lot)
            optimiseur.zero_grad(set_to_none=True)
            perte.backward()
            torch.nn.utils.clip_grad_norm_(reseau.parameters(), 1.0)
            optimiseur.step()
            planif.step()
            pertes.append(float(perte.detach()))
            bilan_train["décisions"] += bilan["décisions"]
            bilan_train["décisions justes"] += bilan["décisions justes"]
        mesure = evaluer(reseau, dev, appareil, roles_max, max_pas=a.max_pas_dev)
        ligne = {"époque": epoque + 1, "perte": round(sum(pertes) / len(pertes), 5), "secondes": round(time.perf_counter() - t0),
                 "train décisions justes %": round(100 * bilan_train["décisions justes"] / max(1, bilan_train["décisions"]), 3),
                 **{f"dev {k}": v for k, v in mesure.items()}}
        journal["époques"].append(ligne)
        print(json.dumps(ligne, ensure_ascii=False), flush=True)
        if a.sauver_chaque_epoque:
            MODELES.mkdir(parents=True, exist_ok=True)
            torch.save({"config": reseau.config, "état": reseau.state_dict(), "journal": journal, "vocabulaire": str(a.dossier / "vocabulaire.json")},
                       MODELES / f"{nom}-e{epoque + 1}.pt")
        if mesure["pas justes %"] > meilleur:
            meilleur = mesure["pas justes %"]
            MODELES.mkdir(parents=True, exist_ok=True)
            torch.save({"config": reseau.config, "état": reseau.state_dict(), "journal": journal, "vocabulaire": str(a.dossier / "vocabulaire.json")},
                       MODELES / f"{nom}.pt")
    journal["secondes"] = round(time.perf_counter() - debut_total)
    (MODELES / f"{nom}.journal.json").write_text(json.dumps(journal, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"meilleur dev pas justes {meilleur} % ; {journal['secondes']} s", flush=True)


if __name__ == "__main__":
    main()
