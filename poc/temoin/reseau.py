"""Le réseau du témoin : le transformeur décodeur du modèle d'interaction (`intellect/interaction_modele.construire_reseau` :
normalisation avant chaque bloc, positions rotatives RoPE, `scaled_dot_product_attention`, plongements partagés avec la sortie), recopié
ici pour une fenêtre de 2 048 jetons (la table des positions du modèle d'interaction s'arrête à 1 024) et sans abandon.

À quoi ça sert : un fichier de Cortex coupé en morceaux de 512 jetons demande souvent plus de 400 jetons d'éditions (médiane 1 032 jetons
par fichier) ; avec 1 024 jetons de fenêtre, 21 commits de Cortex sur 100 tiennent dans la forme de sortie, avec 2 048 : 62 (rapport §0.5).

Les tailles (paramètres comptés plongements compris, vocabulaire 4 096) :
- `04m` : d 64, 3 couches, 4 têtes, cachée 256 → ≈ 0,41 M (le pilote final : 0,41 M) ;
- `2m` : d 128, 8 couches, 4 têtes, cachée 512 → ≈ 2,1 M ;
- `33m` : d 512, 10 couches, 8 têtes, cachée 2 048 → ≈ 33,6 M (le modèle d'interaction : 33,4 M).
"""

from __future__ import annotations

import torch
import torch.nn as nn
import torch.nn.functional as F

FENETRE = 2048
TAILLES = {
    "04m": {"d": 64, "couches": 3, "tetes": 4, "cachee": 256},
    "2m": {"d": 128, "couches": 8, "tetes": 4, "cachee": 512},
    "33m": {"d": 512, "couches": 10, "tetes": 8, "cachee": 2048},
}


class Bloc(nn.Module):
    def __init__(self, d: int, tetes: int, cachee: int):
        super().__init__()
        self.tetes, self.dt = tetes, d // tetes
        self.n1 = nn.LayerNorm(d)
        self.qkv = nn.Linear(d, 3 * d)
        self.proj = nn.Linear(d, d)
        self.n2 = nn.LayerNorm(d)
        self.ffn = nn.Sequential(nn.Linear(d, cachee), nn.GELU(), nn.Linear(cachee, d))

    def forward(self, x, cos, sin, masque=None, cache=None):
        """`masque` None et pas de cache : attention causale pure (l'entraînement) ; sinon `masque` [B, 1, T, Tk] booléen."""
        B, T, d = x.shape
        q, k, v = self.qkv(self.n1(x)).view(B, T, 3, self.tetes, self.dt).permute(2, 0, 3, 1, 4)
        q, k = rotation(q, cos, sin), rotation(k, cos, sin)
        if cache is not None:
            if "k" in cache:
                k = torch.cat([cache["k"], k], dim=2)
                v = torch.cat([cache["v"], v], dim=2)
            cache["k"], cache["v"] = k, v
        if masque is None:
            y = F.scaled_dot_product_attention(q, k, v, is_causal=True)
        else:
            y = F.scaled_dot_product_attention(q, k, v, attn_mask=masque)
        x = x + self.proj(y.transpose(1, 2).reshape(B, T, d))
        return x + self.ffn(self.n2(x))


def rotation(x, cos, sin):
    """La rotation RoPE de x [B, H, T, dt] (Su et al., 2021), angles [B, 1, T, dt/2]."""
    moitie = x.shape[-1] // 2
    cos, sin = cos.to(x.dtype), sin.to(x.dtype)
    x1, x2 = x[..., :moitie], x[..., moitie:]
    return torch.cat([x1 * cos - x2 * sin, x1 * sin + x2 * cos], dim=-1)


class Temoin(nn.Module):
    """`forward(ids, positions=None, masque=None, caches=None, sorties=None)` → logits ; `sorties` [B, T] booléen : les logits des seuls
    jetons marqués, [N, V] (la perte ne porte que sur les éditions)."""

    def __init__(self, vocabulaire: int, d: int, couches: int, tetes: int, cachee: int):
        super().__init__()
        self.config = {"vocabulaire": vocabulaire, "d": d, "couches": couches, "tetes": tetes, "cachee": cachee}
        self.plongement = nn.Embedding(vocabulaire, d, padding_idx=0)
        self.blocs = nn.ModuleList([Bloc(d, tetes, cachee) for _ in range(couches)])
        self.n_fin = nn.LayerNorm(d)
        nn.init.normal_(self.plongement.weight, std=0.02)
        moitie = (d // tetes) // 2
        frequences = 1.0 / (10000 ** (torch.arange(0, moitie, dtype=torch.float32) / moitie))
        angles = torch.arange(FENETRE, dtype=torch.float32)[:, None] * frequences[None, :]
        self.register_buffer("cos_table", angles.cos(), persistent=False)
        self.register_buffer("sin_table", angles.sin(), persistent=False)

    def forward(self, ids, positions=None, masque=None, caches=None, sorties=None):
        B, T = ids.shape
        if positions is None:
            positions = torch.arange(T, device=ids.device)[None].expand(B, T)
        cos, sin = self.cos_table[positions][:, None], self.sin_table[positions][:, None]
        x = self.plongement(ids)
        for k, bloc in enumerate(self.blocs):
            x = bloc(x, cos, sin, masque, None if caches is None else caches[k])
        if sorties is not None:
            x = x[sorties]
        return self.n_fin(x) @ self.plongement.weight.T


def construire(taille: str, vocabulaire: int) -> Temoin:
    return Temoin(vocabulaire, **TAILLES[taille])


def nombre_de_parametres(reseau) -> int:
    return sum(p.numel() for p in reseau.parameters())
