"""L'inférence rapide du pilote sur le code (PLAN-REFLEXION §4, budget d'un pas < 5 ms ; §15) : les mêmes poids que `PiloteCode`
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
les trajectoires (§15 de PLAN-REFLEXION : mêmes trajectoires au glouton).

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
        if len(self.cache_lignes) > self.LIGNES_GARDEES:
            self.cache_lignes.clear()
        cles = [l.tobytes() for l in lignes]
        neuves = [k for k, c in enumerate(cles) if c not in self.cache_lignes]
        if neuves:
            x = self.r.lignes(torch.as_tensor(lignes[neuves]).long())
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


# ═══════════════════════════════ la même inférence en numpy ═══════════════════════════════
# Pour un petit réseau (d = 48 à 64), un appel d'opération torch coûte 5 à 30 µs sur un fil (mesuré le 28 octobre), le calcul lui-même
# moins d'une microseconde : le coût d'un pas est celui des appels. numpy appelle moins cher (1 à 2 µs). Mêmes poids, même ordre des
# opérations ; les produits passent par OpenBLAS au lieu de MKL et la norme est écrite à la main : les nombres diffèrent de ceux de torch
# au dernier chiffre (≈ 1e-6), ce qui ne change un choix que si deux candidats sont à égalité à 1e-6 près — vérifié sur les boucles
# fermées (PLAN-REFLEXION §15). GELU reste celle de torch (la fonction d'erreur exacte), appelée sur la mémoire du tableau.

_SOMME = np.add.reduce


def _ln(x: np.ndarray, w: np.ndarray, b: np.ndarray, eps: float) -> np.ndarray:
    """La norme de couche (`x.mean` passe par une fonction Python de numpy : 60 µs l'appel ; `np.add.reduce`, 2 µs)."""
    n = np.float32(1.0 / x.shape[-1])
    c = x - _SOMME(x, -1, keepdims=True) * n
    v = _SOMME(c * c, -1, keepdims=True) * n
    return c * (1.0 / np.sqrt(v + np.float32(eps))) * w + b


def _norme(x: np.ndarray, eps: float) -> np.ndarray:
    """La norme de couche sans son affine (repliée dans la couche linéaire qui suit : `_replier`) — celle de torch, appelée sur la
    mémoire du tableau (un noyau : 12 µs pour [36, 48], contre 21 µs en sept opérations numpy)."""
    return F.layer_norm(torch.from_numpy(x), (x.shape[-1],), None, None, eps).numpy()


def _replier(norme: tuple, lineaire: tuple) -> tuple:
    """`(x·w + b) @ W + c` = `x @ (w[:, None]·W) + (b @ W + c)` : l'affine d'une norme replié dans la couche linéaire qui la suit
    (deux opérations de moins par norme ; float32, l'ordre des produits change au dernier chiffre)."""
    w, b, eps = norme
    W, c = lineaire
    c = np.zeros(W.shape[1], dtype=np.float32) if c is None else c
    return (w[:, None] * W).astype(np.float32), (b @ W + c).astype(np.float32), eps


def _gelu(x: np.ndarray) -> np.ndarray:
    """GELU exacte (la fonction d'erreur), celle de torch sur la mémoire du tableau : 27 µs pour [36, 192], contre 76 µs pour l'erf
    d'Abramowitz et Stegun en numpy (numpy n'a pas d'erf)."""
    return F.gelu(torch.from_numpy(x)).numpy()


def _softmax(s: np.ndarray) -> np.ndarray:
    return torch.softmax(torch.from_numpy(s), -1).numpy()


class RapideNumpy:
    """`Rapide` en numpy (voir au-dessus) : les poids copiés une fois en tableaux float32 (les matrices transposées pour `x @ W`)."""

    LIGNES_GARDEES = 20000

    def __init__(self, r: PiloteCode):
        from pilote.code_etat import CATEGORIES, DRAPEAUX, TAILLE_CATEGORIE
        from pilote.code_modele import C_CAT, C_DRAP, C_GENRE, C_NOM, C_SYM, C_TEXTE
        r.eval()
        self.r = r
        n = lambda t: t.detach().float().numpy().copy()  # noqa: E731
        lin = lambda m: (n(m.weight).T.copy(), n(m.bias) if m.bias is not None else None)  # noqa: E731
        ln = lambda m: (n(m.weight), n(m.bias), m.eps)  # noqa: E731
        self.d = d = r.d
        L = r.lignes
        self.C = (C_GENRE, C_SYM, C_CAT, C_DRAP, C_NOM, C_TEXTE)
        self.genre, self.sym, self.place, self.cat = n(L.genre.weight), n(L.sym.weight), n(L.place), n(L.cat.weight)
        self.drap = n(L.drap.weight).T.copy()
        self.jeton, self.nom, self.texte, self.norme_lignes = n(L.jeton.weight), n(L.nom.weight).T.copy(), n(L.texte.weight).T.copy(), ln(L.norme)
        self.bits = (2 ** np.arange(DRAPEAUX)).astype(np.int64)
        self.decalage = (np.arange(CATEGORIES) * TAILLE_CATEGORIE).astype(np.int64)
        self.cls = n(r.cls)
        self.tetes = r.decodeur.layers[0].self_attn.num_heads
        self.enc = []
        for c in (r.encodeur.layers if hasattr(r, "encodeur") else []):       # un `PiloteGraphe` n'a pas d'encodeur transformeur
            self.enc.append({"n1_qkv": _replier(ln(c.norm1), (n(c.self_attn.in_proj_weight).T.copy(), n(c.self_attn.in_proj_bias))),
                             "o": lin(c.self_attn.out_proj), "n2_l1": _replier(ln(c.norm2), lin(c.linear1)), "l2": lin(c.linear2)})
        self.fin_encodeur = ln(r.fin_encodeur)
        self.hors_l1, self.hors_l2 = lin(r.hors[0]), lin(r.hors[2])
        self.sorte_decision, self.position, self.rang, self.debut = n(r.sorte_decision.weight), n(r.position.weight), n(r.rang.weight), n(r.debut)
        self.dec = []
        for c in r.decodeur.layers:
            sa, ca = c.self_attn, c.multihead_attn
            w, b = n(ca.in_proj_weight), n(ca.in_proj_bias)
            self.dec.append({"n1_qkv": _replier(ln(c.norm1), (n(sa.in_proj_weight).T.copy(), n(sa.in_proj_bias))), "o": lin(sa.out_proj),
                             "n2_q": _replier(ln(c.norm2), (w[:d].T.copy(), b[:d])), "kv": (w[d:].T.copy(), b[d:]), "co": lin(ca.out_proj),
                             "n3_l1": _replier(ln(c.norm3), lin(c.linear1)), "l2": lin(c.linear2)})
        self.fin_requete = _replier(ln(r.fin_decodeur), lin(r.requete))
        self.candidat = _replier(ln(r.candidat[0]), lin(r.candidat[1]))
        self.cle = lin(r.cle)
        self.cache_lignes: dict[bytes, np.ndarray] = {}
        self.racine_d = np.float32(math.sqrt(d))

    def lignes(self, lignes: np.ndarray) -> np.ndarray:
        """`Lignes.forward` sur [E, L] → [E, d]."""
        C_GENRE, C_SYM, C_CAT, C_DRAP, C_NOM, C_TEXTE = self.C
        lignes = lignes.astype(np.int64)
        sym = lignes[:, C_SYM]
        x = self.genre[lignes[:, C_GENRE]]
        x = x + (self.sym[sym] + (sym > 0)[..., None] * self.place).sum(-2)
        x = x + self.cat[lignes[:, C_CAT] + self.decalage].sum(-2)
        bits = ((lignes[:, C_DRAP][:, None] & self.bits) > 0).astype(np.float32)
        x = x + bits @ self.drap
        x = x + self._moyenne(lignes[:, C_NOM]) @ self.nom + self._moyenne(lignes[:, C_TEXTE]) @ self.texte
        return _ln(x, *self.norme_lignes).astype(np.float32)

    def _moyenne(self, ids: np.ndarray) -> np.ndarray:
        e = self.jeton[ids]
        k = np.maximum((ids > 0).sum(-1, keepdims=True), 1).astype(np.float32)
        return e.sum(-2) / k

    def plonger(self, lignes: np.ndarray) -> np.ndarray:
        if len(self.cache_lignes) > self.LIGNES_GARDEES:
            self.cache_lignes.clear()
        cles = [l.tobytes() for l in lignes]
        neuves = [k for k, c in enumerate(cles) if c not in self.cache_lignes]
        if neuves:
            x = self.lignes(lignes[neuves])
            for k, v in zip(neuves, x):
                self.cache_lignes[cles[k]] = v
        return np.stack([self.cache_lignes[c] for c in cles])

    def _attention(self, q: np.ndarray, k: np.ndarray, v: np.ndarray, masque: np.ndarray | None = None) -> np.ndarray:
        """q [h, P, hd], k et v [h, T, hd] → [P, d]."""
        s = (q @ k.transpose(0, 2, 1)) * np.float32(1.0 / math.sqrt(q.shape[-1]))
        if masque is not None:
            s = np.where(masque, s, np.float32(-np.inf))
        a = _softmax(s) @ v
        return a.transpose(1, 0, 2).reshape(q.shape[1], -1)

    def pas(self, lignes: np.ndarray) -> "PasNumpy":
        d, h = self.d, self.tetes
        hd = d // h
        x = np.concatenate([self.cls[None], self.plonger(lignes)], 0)
        E = x.shape[0]
        for c in self.enc:
            W, b, eps = c["n1_qkv"]
            qkv = _norme(x, eps) @ W + b
            q, k, v = qkv.reshape(E, 3, h, hd).transpose(1, 2, 0, 3)
            x = x + self._attention(q, k, v) @ c["o"][0] + c["o"][1]
            W, b, eps = c["n2_l1"]
            x = x + _gelu(_norme(x, eps) @ W + b) @ c["l2"][0] + c["l2"][1]
        H = _ln(x, *self.fin_encodeur).astype(np.float32)
        memoire = []
        for c in self.dec:
            kv = H @ c["kv"][0] + c["kv"][1]
            k, v = kv[:, :d], kv[:, d:]
            memoire.append((k.reshape(E, h, hd).transpose(1, 0, 2).copy(), v.reshape(E, h, hd).transpose(1, 0, 2).copy()))
        return PasNumpy(self, H, memoire)


class PasNumpy:
    """`Pas` en numpy : mêmes méthodes, des tableaux au lieu de tenseurs."""

    def __init__(self, q: RapideNumpy, H: np.ndarray, memoire: list):
        self.q, self.H, self.memoire = q, H, memoire
        self.cles = [None] * len(q.dec)
        self.valeurs = [None] * len(q.dec)
        self.attente: list[np.ndarray] = []
        self.position = 0
        self.Hhors = np.zeros((0, q.d), dtype=np.float32)

    def ajouter(self, sorte: int, contexte: int, precedent: np.ndarray | None) -> None:
        q = self.q
        prec = q.debut if precedent is None else precedent
        self.attente.append(q.sorte_decision[sorte] + q.sym[contexte] + prec + q.position[min(self.position, 63)])
        self.position += 1

    def requete(self) -> np.ndarray:
        q = self.q
        d, h = q.d, q.tetes
        hd = d // h
        x = self.attente[0][None] if len(self.attente) == 1 else np.stack(self.attente)
        P = x.shape[0]
        for k, c in enumerate(q.dec):
            W, b, eps = c["n1_qkv"]
            qkv = _norme(x, eps) @ W + b
            qq, kk, vv = qkv.reshape(P, 3, h, hd).transpose(1, 2, 0, 3)
            if self.cles[k] is not None:
                kk = np.concatenate([self.cles[k], kk], 1)
                vv = np.concatenate([self.valeurs[k], vv], 1)
            self.cles[k], self.valeurs[k] = kk, vv
            T = kk.shape[1]
            masque = np.tril(np.ones((P, T), dtype=bool), T - P) if P > 1 else None
            x = x + q._attention(qq, kk, vv, masque) @ c["o"][0] + c["o"][1]
            W, b, eps = c["n2_q"]
            qq = (_norme(x, eps) @ W + b).reshape(P, h, hd).transpose(1, 0, 2)
            mk, mv = self.memoire[k]
            x = x + q._attention(qq, mk, mv) @ c["co"][0] + c["co"][1]
            W, b, eps = c["n3_l1"]
            x = x + _gelu(_norme(x, eps) @ W + b) @ c["l2"][0] + c["l2"][1]
        self.attente = []
        W, b, eps = q.fin_requete
        return _norme(x[-1], eps) @ W + b

    def hors(self, lignes_hors: np.ndarray | None) -> None:
        q = self.q
        if lignes_hors is None or not len(lignes_hors):
            self.Hhors = np.zeros((0, q.d), dtype=np.float32)
        else:
            x = q.lignes(np.asarray(lignes_hors))
            x = _gelu(x @ q.hors_l1[0] + q.hors_l1[1]) @ q.hors_l2[0] + q.hors_l2[1]
            self.Hhors = x.astype(np.float32)

    def vecteurs(self, cands: np.ndarray) -> np.ndarray:
        """Les vecteurs des candidats ; deux candidats identiques (« False » connu deux fois) sont calculés une fois : ils ont alors
        exactement le même score (OpenBLAS ne calcule pas deux lignes égales d'un produit par le même noyau : leurs scores différaient au
        dernier chiffre, et l'argmax tombait sur le second)."""
        c = np.asarray(cands, dtype=np.int64)
        uniques, inverse = _uniques(c)
        return self._vecteurs(c) if inverse is None else self._vecteurs(uniques)[inverse]

    def _vecteurs(self, c: np.ndarray) -> np.ndarray:
        q = self.q
        elem, sym, rang, hors = c[:, 0], c[:, 1], c[:, 2], c[:, 3]
        v = q.sym[sym] + q.rang[np.clip(rang, 0, RANGS - 1)]
        v = v + (elem >= 0)[:, None] * self.H[np.maximum(elem + 1, 0)]
        if self.Hhors.shape[0]:
            v = v + (hors >= 0)[:, None] * self.Hhors[np.maximum(hors, 0)]
        W, b, eps = q.candidat
        return (_norme(v, eps) @ W + b).astype(np.float32)

    def scorer(self, cands: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Les scores et les vecteurs des candidats ; deux candidats identiques sont calculés une fois (`_uniques`) : ils ont alors
        exactement le même score, et l'argmax prend le premier. (Garder les vecteurs d'une décision à l'autre du pas a été essayé : plus
        lent, 1,63 ms par pas contre 1,43 — les lignes reviennent peu, le dictionnaire coûte plus que le produit.)"""
        Q = self.requete()
        c = np.asarray(cands, dtype=np.int64)
        uniques, inverse = _uniques(c)
        V = self._vecteurs(uniques)
        s = ((V @ self.q.cle[0] + self.q.cle[1]) @ Q) / self.q.racine_d
        return (s, V) if inverse is None else (s[inverse], V[inverse])


def _uniques(c: np.ndarray) -> tuple[np.ndarray, np.ndarray | None]:
    """Les lignes distinctes de c dans l'ordre de leur première apparition, et l'indice de chaque ligne parmi elles (rien si toutes sont
    distinctes : le cas courant, vérifié par un ensemble de tuples, sans `np.unique` qui trie)."""
    lignes = list(map(tuple, c.tolist()))
    if len(set(lignes)) == len(lignes):
        return c, None
    place: dict[tuple, int] = {}
    premiere: dict[tuple, int] = {}
    inverse = []
    for k, l in enumerate(lignes):
        inverse.append(place.setdefault(l, len(place)))
        premiere.setdefault(l, k)
    return c[[premiere[l] for l in place]], np.array(inverse, dtype=np.int64)
