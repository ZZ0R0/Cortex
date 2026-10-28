"""Le réseau du pilote sur le code (PLAN-REFLEXION §11) : un encodeur lit les éléments de l'état, un décodeur prend les décisions d'une
action l'une après l'autre, chacune en POINTANT un candidat de la liste que le `Constructeur` (`code_etat.py`) a calculée.

À quoi ça sert : sur 2Wiki, le pilote a trois sorties (sorte, pointeur, texte) lues sur un élément de décision par pas (`modele.py`). Sur
le code, une action a de 1 à 30 décisions (la sorte ; puis, pour un `<op> créer`, le calque, le type, chaque rôle et son nœud, chaque
attribut et sa valeur, FIN). Toutes ont la même forme — choisir un candidat dans une liste — donc une seule tête suffit : le score d'un
candidat est le produit scalaire entre la requête de la décision et le vecteur du candidat. Le vecteur d'un candidat est fait de ce qu'il
désigne : l'élément de l'état (après l'encodeur : un nœud, une valeur du but), le symbole (un type, un rôle, une valeur connue, un mot),
le rang, ou la ligne d'un nœud hors de l'état (une partie à ouvrir). Aucune sortie n'a la taille d'un vocabulaire : un type, un rôle ou
un sous-but nouveau du schéma est un candidat de plus, pas un paramètre de plus.

**L'état ne grandit pas avec la tâche** : chaque pas est lu seul — la fenêtre bornée de l'environnement (le but de chaque cadre, la vue
du nœud en cours, 4 retours, 3 résultats, 12 vus) est tout ce que le réseau voit ; une sous-tâche finie n'est qu'un élément (son résultat).

Exemple : `r = PiloteCode(symboles=2000, jetons=4000, d=128, couches=3)` ; `perte, bilan = r.perte(lot)` ;
`r.choisir(etat_tenseurs, decisions…)` (voir `code_boucle.py`).
"""

from __future__ import annotations

import math

import torch
from torch import nn

from pilote.code_etat import CATEGORIES, DECISIONS, DRAPEAUX, NOM_MAX, SYMBOLES_PAR_ELEMENT, TAILLE_CATEGORIE, TEXTE_MAX, GENRES

C_GENRE = 0
C_SYM = slice(1, 1 + SYMBOLES_PAR_ELEMENT)
C_CAT = slice(1 + SYMBOLES_PAR_ELEMENT, 1 + SYMBOLES_PAR_ELEMENT + CATEGORIES)
C_DRAP = 1 + SYMBOLES_PAR_ELEMENT + CATEGORIES
C_NOM = slice(C_DRAP + 1, C_DRAP + 1 + NOM_MAX)
C_TEXTE = slice(C_DRAP + 1 + NOM_MAX, C_DRAP + 1 + NOM_MAX + TEXTE_MAX)
RANGS = 64

CONFIGURATIONS = {
    "02m": {"d": 48, "couches": 2, "couches_decodeur": 1, "tetes": 4},
    "05m": {"d": 64, "couches": 3, "couches_decodeur": 2, "tetes": 4},
    "2m": {"d": 128, "couches": 4, "couches_decodeur": 2, "tetes": 4},
    "7m": {"d": 256, "couches": 5, "couches_decodeur": 3, "tetes": 8},
    "17m": {"d": 384, "couches": 8, "couches_decodeur": 4, "tetes": 8},
}


class Lignes(nn.Module):
    """Une ligne d'entiers (`code_etat.Etat.ligne`) en vecteur : somme des plongements du genre, des symboles (chacun avec le vecteur de
    sa place), des catégories, des drapeaux, de la moyenne des jetons du nom et de celle des jetons du texte."""

    def __init__(self, symboles: int, jetons: int, d: int):
        super().__init__()
        self.genre = nn.Embedding(GENRES, d)
        self.sym = nn.Embedding(symboles, d, padding_idx=0)
        self.place = nn.Parameter(torch.zeros(SYMBOLES_PAR_ELEMENT, d))
        self.cat = nn.Embedding(CATEGORIES * TAILLE_CATEGORIE, d)
        self.drap = nn.Linear(DRAPEAUX, d, bias=False)
        self.jeton = nn.Embedding(jetons, d, padding_idx=0)
        self.nom = nn.Linear(d, d, bias=False)
        self.texte = nn.Linear(d, d, bias=False)
        self.norme = nn.LayerNorm(d)
        self.register_buffer("bits", 2 ** torch.arange(DRAPEAUX), persistent=False)
        self.register_buffer("decalage", torch.arange(CATEGORIES) * TAILLE_CATEGORIE, persistent=False)

    def moyenne(self, ids: torch.Tensor) -> torch.Tensor:
        e = self.jeton(ids)
        n = (ids > 0).sum(-1, keepdim=True).clamp(min=1)
        return e.sum(-2) / n

    def forward(self, lignes: torch.Tensor) -> torch.Tensor:
        lignes = lignes.long()
        sym = lignes[..., C_SYM]
        x = self.genre(lignes[..., C_GENRE])
        x = x + (self.sym(sym) + (sym > 0).unsqueeze(-1) * self.place).sum(-2)
        x = x + self.cat(lignes[..., C_CAT] + self.decalage).sum(-2)
        bits = ((lignes[..., C_DRAP].unsqueeze(-1) & self.bits) > 0).float()
        x = x + self.drap(bits)
        x = x + self.nom(self.moyenne(lignes[..., C_NOM])) + self.texte(self.moyenne(lignes[..., C_TEXTE]))
        return self.norme(x)


class PiloteCode(nn.Module):
    def __init__(self, symboles: int, jetons: int, d: int = 128, couches: int = 4, couches_decodeur: int = 2, tetes: int = 4,
                 abandon: float = 0.0):
        super().__init__()
        self.config = {"symboles": symboles, "jetons": jetons, "d": d, "couches": couches, "couches_decodeur": couches_decodeur,
                       "tetes": tetes, "abandon": abandon}
        self.d = d
        self.lignes = Lignes(symboles, jetons, d)
        self.cls = nn.Parameter(torch.randn(d) * 0.02)
        couche = nn.TransformerEncoderLayer(d, tetes, 4 * d, abandon, batch_first=True, norm_first=True, activation="gelu")
        self.encodeur = nn.TransformerEncoder(couche, couches, enable_nested_tensor=False)
        self.fin_encodeur = nn.LayerNorm(d)
        self.hors = nn.Sequential(nn.Linear(d, d), nn.GELU(), nn.Linear(d, d))
        self.sorte_decision = nn.Embedding(len(DECISIONS), d)
        self.position = nn.Embedding(64, d)
        self.rang = nn.Embedding(RANGS, d)
        self.debut = nn.Parameter(torch.randn(d) * 0.02)
        couche_d = nn.TransformerDecoderLayer(d, tetes, 4 * d, abandon, batch_first=True, norm_first=True, activation="gelu")
        self.decodeur = nn.TransformerDecoder(couche_d, couches_decodeur)
        self.fin_decodeur = nn.LayerNorm(d)
        self.requete = nn.Linear(d, d)
        self.cle = nn.Linear(d, d)
        self.candidat = nn.Sequential(nn.LayerNorm(d), nn.Linear(d, d))

    # ── l'état ──
    def encoder(self, lignes: torch.Tensor, masque: torch.Tensor) -> torch.Tensor:
        """lignes [B, E, L], masque [B, E] (vrai = élément) → H [B, 1 + E, d] (la position 0 est le résumé)."""
        x = self.lignes(lignes)
        x = torch.cat([self.cls.expand(x.shape[0], 1, -1), x], 1)
        m = torch.cat([torch.ones_like(masque[:, :1]), masque], 1)
        h = self.encodeur(x, src_key_padding_mask=~m)
        return self.fin_encodeur(h)

    # ── les candidats ──
    def vecteurs_des_candidats(self, H: torch.Tensor, Hhors: torch.Tensor, lot_du_candidat: torch.Tensor, cands: torch.Tensor) -> torch.Tensor:
        """cands [N, 4] (élément, symbole, rang, hors) → [N, d]. L'élément k de l'état est H[b, 1 + k]."""
        elem, sym, rang, hors = cands.long().unbind(-1)
        v = self.lignes.sym(sym) + self.rang(rang.clamp(0, RANGS - 1))
        a_elem = elem >= 0
        v = v + a_elem.unsqueeze(-1) * H[lot_du_candidat, (elem + 1).clamp(min=0)]
        a_hors = hors >= 0
        if Hhors.shape[0]:
            v = v + a_hors.unsqueeze(-1) * Hhors[hors.clamp(min=0)]
        return self.candidat(v)

    def entrees_du_decodeur(self, H: torch.Tensor, sortes: torch.Tensor, contextes: torch.Tensor, precedents: torch.Tensor) -> torch.Tensor:
        """sortes, contextes [B, D] ; precedents [B, D, d] (le vecteur du candidat choisi à la décision d'avant ; le début pour la
        première) → [B, D, d]."""
        D = sortes.shape[1]
        pos = torch.arange(D, device=sortes.device).clamp(max=63)
        return self.sorte_decision(sortes) + self.lignes.sym(contextes) + precedents + self.position(pos)

    def decoder(self, x: torch.Tensor, H: torch.Tensor, masque_h: torch.Tensor, masque_d: torch.Tensor) -> torch.Tensor:
        D = x.shape[1]
        causal = torch.triu(torch.ones(D, D, dtype=torch.bool, device=x.device), 1)
        y = self.decodeur(x, H, tgt_mask=causal, tgt_key_padding_mask=~masque_d, memory_key_padding_mask=~masque_h)
        return self.requete(self.fin_decodeur(y))

    # ── l'entraînement ──
    def perte(self, lot: dict) -> tuple[torch.Tensor, dict]:
        """La perte d'imitation d'un lot (`code_entrainer.assembler`) : pour chaque décision, −log de la probabilité totale des candidats
        qui portent la clé du solveur. Rend (perte moyenne par décision, bilan : décisions justes, actions justes)."""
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
            bilan = {"décisions": int(actives.sum()), "décisions justes": int(juste[actives].sum()),
                     "actions": B, "actions justes": int(juste_d.all(1).sum())}
        return perte, bilan

    def scores_du_lot(self, lot: dict) -> tuple[torch.Tensor, torch.Tensor]:
        """Le score de chaque candidat de chaque décision du lot, les décisions d'avant forcées sur le choix du solveur ; rend (scores
        [N], H)."""
        H = self.encoder(lot["lignes"], lot["masque"])
        masque_h = torch.cat([torch.ones_like(lot["masque"][:, :1]), lot["masque"]], 1)
        Hhors = self.hors(self.lignes(lot["hors"])) if lot["hors"].shape[0] else lot["hors"].new_zeros((0, self.d), dtype=H.dtype)
        V = self.vecteurs_des_candidats(H, Hhors, lot["lot_du_candidat"], lot["candidats"])          # [N, d]
        B, D = lot["sortes"].shape
        choisis = torch.zeros(B, D, self.d, device=H.device, dtype=V.dtype)
        choisis[:, 0] = self.debut
        if D > 1:
            precedents = V[lot["choisi"][:, :-1].clamp(min=0)] * (lot["choisi"][:, :-1] >= 0).unsqueeze(-1)
            choisis[:, 1:] = precedents
        x = self.entrees_du_decodeur(H, lot["sortes"], lot["contextes"], choisis)
        Q = self.decoder(x, H, masque_h, lot["masque_d"])                                           # [B, D, d]
        g = lot["groupe"]                                                                              # [N] = b * D + j
        scores = (Q.reshape(B * D, -1)[g] * self.cle(V)).sum(-1) / math.sqrt(self.d)
        return scores, H

    # ── l'inférence ──
    @torch.no_grad()
    def preparer(self, lignes: torch.Tensor, hors: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        """L'état d'un pas encodé une fois : (H [1, 1 + E, d], Hhors [X, d])."""
        masque = torch.ones(1, lignes.shape[0], dtype=torch.bool, device=lignes.device)
        H = self.encoder(lignes.unsqueeze(0), masque)
        Hhors = self.hors(self.lignes(hors)) if hors.shape[0] else H.new_zeros((0, self.d))
        return H, Hhors

    @torch.no_grad()
    def scorer(self, H: torch.Tensor, Hhors: torch.Tensor, sortes: list[int], contextes: list[int], precedents: list[torch.Tensor],
               cands: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        """Les scores des candidats de la décision suivante, sachant les décisions déjà prises (leurs vecteurs) ; rend (scores [C],
        vecteurs [C, d] — le vecteur du candidat choisi entre dans la décision suivante)."""
        dev = H.device
        D = len(sortes)
        x_prec = torch.stack([self.debut] + precedents[:D - 1]).unsqueeze(0)
        x = self.entrees_du_decodeur(H, torch.tensor([sortes], device=dev), torch.tensor([contextes], device=dev), x_prec)
        masque_h = torch.ones(1, H.shape[1], dtype=torch.bool, device=dev)
        masque_d = torch.ones(1, D, dtype=torch.bool, device=dev)
        Q = self.decoder(x, H, masque_h, masque_d)[0, -1]
        V = self.vecteurs_des_candidats(H, Hhors, torch.zeros(cands.shape[0], dtype=torch.long, device=dev), cands)
        return (self.cle(V) @ Q) / math.sqrt(self.d), V


def construire(symboles: int, jetons: int, taille: str = "2m") -> PiloteCode:
    return PiloteCode(symboles, jetons, **CONFIGURATIONS[taille])


def parametres(r: nn.Module) -> int:
    return sum(p.numel() for p in r.parameters())
