"""L'inférence rapide du pilote sur le code (PLAN-REFLEXION §4, budget d'un pas < 5 ms ; §14) : les mêmes poids que `PiloteCode`
(`code_modele.py`), lus autrement, pour qu'un pas coûte le moins d'appels possible.

À quoi ça sert : en boucle fermée, une action est une suite de décisions (la sorte, puis le calque, le type, chaque partie… : 1 à 30) ;
`PiloteCode.scorer` refait à chaque décision tout le décodeur sur toutes les décisions déjà prises (O(D²) appels de modules, 2,9 ms par
décision mesurées le 28 octobre), et recalcule le vecteur de chaque candidat. Ici :

1. **le décodeur garde ses clés et valeurs** (l'attention est causale : la sortie de la décision j ne dépend que des décisions ≤ j) — une
   décision ne passe dans chaque couche qu'une fois, avec des opérations écrites à la main (`F.linear`, `F.layer_norm`,
   `F.scaled_dot_product_attention`), sans le détour des modules ;
2. **les clés et valeurs de l'état** (l'attention croisée de chaque couche du décodeur sur l'encodeur) sont calculées une fois par pas ;
3. **une ligne de l'état encodée une fois** : le plongement d'une ligne (`Lignes`) ne dépend que de la ligne ; d'un pas à l'autre, la
   plupart des lignes reviennent (les nœuds de la fenêtre que l'action n'a pas touchés), leur plongement est gardé (clé : les octets de
   la ligne) ;
4. **une décision à un seul candidat** ne demande aucun score : sa position entre dans le décodeur avec la décision suivante.

Les nombres sont ceux de `PiloteCode` aux arrondis près (mêmes poids, même ordre des additions ; seules la forme des produits et leur
découpage changent) : le test `test_l_inference_rapide_rend_les_scores_du_modele` le vérifie à 1e-4, et la boucle fermée le vérifie sur
les trajectoires (§14 de PLAN-REFLEXION : mêmes trajectoires au glouton).

Exemple : `rapide = Rapide(reseau)` ; `pas = rapide.pas(lignes)` ; `pas.ajouter(K["sorte"], 0, None)` ;
`scores, V = pas.scorer(candidats)` ; `pas.ajouter(K["calque"], contexte, V[i])` ; …
"""

from __future__ import annotations

import math

import numpy as np
import torch
import torch.nn.functional as F

from pilote.code_modele import RANGS, PiloteCode


class Rapide:
    """Les poids d'un `PiloteCode` en évaluation, rangés pour l'inférence pas à pas (voir l'en-tête). Garde le plongement des lignes déjà
    vues (`cache_lignes`, borné)."""

    LIGNES_GARDEES = 20000

    def __init__(self, r: PiloteCode):
        r.eval()
        self.r = r
        self.d = r.d
        self.couches = []
        for L in r.decodeur.layers:
            sa, ca = L.self_attn, L.multihead_attn
            d = self.d
            self.couches.append({
                "n1": (L.norm1.weight, L.norm1.bias, L.norm1.eps), "n2": (L.norm2.weight, L.norm2.bias, L.norm2.eps),
                "n3": (L.norm3.weight, L.norm3.bias, L.norm3.eps),
                "sa": (sa.in_proj_weight, sa.in_proj_bias), "sa_o": (sa.out_proj.weight, sa.out_proj.bias),
                "ca_q": (ca.in_proj_weight[:d], ca.in_proj_bias[:d]), "ca_kv": (ca.in_proj_weight[d:], ca.in_proj_bias[d:]),
                "ca_o": (ca.out_proj.weight, ca.out_proj.bias),
                "l1": (L.linear1.weight, L.linear1.bias), "l2": (L.linear2.weight, L.linear2.bias)})
        self.tetes = r.decodeur.layers[0].self_attn.num_heads
        self.cache_lignes: dict[bytes, torch.Tensor] = {}
        self.racine_d = math.sqrt(self.d)

    @torch.inference_mode()
    def plonger(self, lignes: np.ndarray) -> torch.Tensor:
        """Les plongements (`Lignes`) des lignes [E, L] → [E, d] ; une ligne déjà vue n'est pas recalculée."""
        cles = [l.tobytes() for l in lignes]
        neuves = [k for k, c in enumerate(cles) if c not in self.cache_lignes]
        if neuves:
            x = self.r.lignes(torch.as_tensor(lignes[neuves]).long())
            if len(self.cache_lignes) > self.LIGNES_GARDEES:
                self.cache_lignes.clear()
            for k, v in zip(neuves, x):
                self.cache_lignes[cles[k]] = v
        return torch.stack([self.cache_lignes[c] for c in cles])

    @torch.inference_mode()
    def pas(self, lignes: np.ndarray) -> "Pas":
        """L'état d'un pas encodé une fois (comme `PiloteCode.encoder`), et les clés et valeurs de l'attention croisée de chaque couche."""
        r = self.r
        x = self.plonger(lignes).unsqueeze(0)
        x = torch.cat([r.cls.expand(1, 1, -1), x], 1)
        masque = torch.zeros(1, x.shape[1], dtype=torch.bool)
        H = r.fin_encodeur(r.encodeur(x, src_key_padding_mask=masque))[0]                 # [1 + E, d]
        memoire = []
        h, hd = self.tetes, self.d // self.tetes
        for c in self.couches:
            kv = F.linear(H, *c["ca_kv"])                                                  # [M, 2d]
            k, v = kv.split(self.d, -1)
            memoire.append((k.reshape(-1, h, hd).transpose(0, 1), v.reshape(-1, h, hd).transpose(0, 1)))
        return Pas(self, H, memoire)


class Pas:
    """Un pas en cours : l'état encodé, les décisions déjà entrées dans le décodeur (leurs clés et valeurs par couche), celles qui
    attendent d'y entrer (les décisions forcées), la décision suivante à scorer."""

    def __init__(self, rapide: Rapide, H: torch.Tensor, memoire: list):
        self.q, self.H, self.memoire = rapide, H, memoire
        self.cles = [None] * len(rapide.couches)
        self.valeurs = [None] * len(rapide.couches)
        self.attente: list[torch.Tensor] = []
        self.position = 0
        self.Hhors = H.new_zeros((0, rapide.d))

    @torch.inference_mode()
    def ajouter(self, sorte: int, contexte: int, precedent: torch.Tensor | None) -> None:
        """Une décision de plus dans l'action : son entrée du décodeur (`PiloteCode.entrees_du_decodeur` : la sorte de la décision, son
        contexte, le vecteur du candidat choisi avant — le début pour la première —, sa position)."""
        r = self.q.r
        prec = r.debut if precedent is None else precedent
        x = r.sorte_decision.weight[sorte] + r.lignes.sym.weight[contexte] + prec + r.position.weight[min(self.position, 63)]
        self.attente.append(x)
        self.position += 1

    @torch.inference_mode()
    def requete(self) -> torch.Tensor:
        """La requête de la dernière décision entrée [d] : les décisions en attente passent dans chaque couche (attention causale sur les
        clés gardées, attention croisée sur l'état), puis la norme finale et `requete`."""
        q, r = self.q, self.q.r
        x = torch.stack(self.attente)                                                     # [P, d]
        P = x.shape[0]
        h, hd, d = q.tetes, q.d // q.tetes, q.d
        for k, c in enumerate(q.couches):
            y = F.layer_norm(x, (d,), *c["n1"])
            qkv = F.linear(y, *c["sa"])
            qq, kk, vv = qkv.split(d, -1)
            qq = qq.reshape(P, h, hd).transpose(0, 1)
            kk = kk.reshape(P, h, hd).transpose(0, 1)
            vv = vv.reshape(P, h, hd).transpose(0, 1)
            if self.cles[k] is not None:
                kk = torch.cat([self.cles[k], kk], 1)
                vv = torch.cat([self.valeurs[k], vv], 1)
            self.cles[k], self.valeurs[k] = kk, vv
            T = kk.shape[1]
            if P > 1:              # causal à l'intérieur des décisions en attente : la j-ième voit les gardées et les j premières
                masque = torch.ones(P, T, dtype=torch.bool).tril(T - P)
                a = F.scaled_dot_product_attention(qq, kk, vv, attn_mask=masque)
            else:
                a = F.scaled_dot_product_attention(qq, kk, vv)
            x = x + F.linear(a.transpose(0, 1).reshape(P, d), *c["sa_o"])
            y = F.layer_norm(x, (d,), *c["n2"])
            qq = F.linear(y, *c["ca_q"]).reshape(P, h, hd).transpose(0, 1)
            mk, mv = self.memoire[k]
            a = F.scaled_dot_product_attention(qq, mk, mv)
            x = x + F.linear(a.transpose(0, 1).reshape(P, d), *c["ca_o"])
            y = F.layer_norm(x, (d,), *c["n3"])
            x = x + F.linear(F.gelu(F.linear(y, *c["l1"])), *c["l2"])
        self.attente = []
        return r.requete(r.fin_decodeur(x[-1]))

    @torch.inference_mode()
    def hors(self, lignes_hors: np.ndarray | None) -> None:
        """Les nœuds hors de l'état que les candidats de la décision suivante désignent (une partie à ouvrir) : `hors(lignes(…))`."""
        r = self.q.r
        if lignes_hors is None or not len(lignes_hors):
            self.Hhors = self.H.new_zeros((0, self.q.d))
        else:
            self.Hhors = r.hors(r.lignes(torch.as_tensor(lignes_hors).long()))

    @torch.inference_mode()
    def vecteurs(self, cands: np.ndarray) -> torch.Tensor:
        """Les vecteurs des candidats [C, 4] (élément, symbole, rang, hors) → [C, d], comme `PiloteCode.vecteurs_des_candidats` (mêmes
        additions, même ordre)."""
        r = self.q.r
        c = torch.as_tensor(cands).long()
        elem, sym, rang, hors = c.unbind(-1)
        v = r.lignes.sym(sym) + r.rang(rang.clamp(0, RANGS - 1))
        v = v + (elem >= 0).unsqueeze(-1) * self.H[(elem + 1).clamp(min=0)]
        if self.Hhors.shape[0]:
            v = v + (hors >= 0).unsqueeze(-1) * self.Hhors[hors.clamp(min=0)]
        return r.candidat(v)

    @torch.inference_mode()
    def scorer(self, cands: np.ndarray) -> tuple[torch.Tensor, torch.Tensor]:
        """Les scores des candidats de la dernière décision entrée, et leurs vecteurs (celui du candidat choisi entre dans la suivante)."""
        Q = self.requete()
        V = self.vecteurs(cands)
        return (self.q.r.cle(V) @ Q) / self.q.racine_d, V
