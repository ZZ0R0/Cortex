"""Le réseau du pilote : UN transformeur, trois sorties — la sorte d'action, le pointeur, le texte (PLAN-REFLEXION §7 point 3, §9).

À quoi ça sert : à chaque pas, le réseau lit l'état que takalaya présente (`etat.Etat`) comme une suite d'ÉLÉMENTS, pas comme un texte :

- les jetons de la question (`QTOK`) ;
- les relations que l'exécuteur sait suivre (`REL`), chacune présentée par son descriptif en jetons (`etat.descriptif_de_relation` :
  « director : direct agent ») — aucune relation n'a de paramètre propre ;
- pour chaque action déjà faite, un élément d'historique (`HIST` : sa sorte, la relation, ses arguments, la décision rendue) et les nœuds
  rendus (`NOEUD` : nature, nom en jetons moyennés, relation d'arrivée, rang, compte, égalité, slot, slot parent, relations disponibles) ;
- pour chaque nœud, une SORTIE par relation qu'il a dans la base (`SORTIE` : le descriptif de la relation, le slot du nœud) — ce que
  takalaya permet, présenté au réseau ; la relation d'un `follow` se choisit en pointant une sortie du nœud choisi ;
- un élément de décision par pas (`ACT`) : c'est là que le réseau lit sa décision ;
- la phrase en cours (`SAY_*`) : un jeton, ou un nœud recopié (le vecteur du nœud, jamais ses lettres).

Les trois sorties, lues sur la décision du pas (et sur chaque position de la phrase) :
1. **la sorte** : `resolve`, `follow`, `compare`, `same`, `duration`, `answer`, `refuse` — une liste fermée, masquée par ce que takalaya
   permet ;
2. **le pointeur** : un nœud parmi ceux présents (le premier argument ; le second, sachant le premier), une relation parmi celles que ce
   nœud a dans la base, un intervalle de la question pour `resolve` (début, puis fin) — tous masqués ;
3. **le texte** : la phrase finale, jeton par jeton, où chaque position choisit entre un jeton du vocabulaire et un nœud présent
   (recopier « Xawery Żuławski » = un seul choix : pointer son nœud).

**L'attention par pas** (`masque_d_attention`) : chaque élément porte le pas où il est né (`ne`) ; il ne voit que les éléments nés au plus
tard au même pas. Toute une trajectoire s'entraîne donc en un seul passage, sans qu'une décision voie l'avenir. La phrase est causale.

Exemple : `r = construire_reseau(vocabulaire=6000, d=256, couches=5)` ; `H = r(lot)` ; `r.perte(H, lot)`.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from pilote.etat import (A_DEUX_NOEUDS, DECISIONS, ETENDUE_MAX, NOM_MAX, PAS_MAX, S_FOLLOW, S_RESOLVE, SLOTS_MAX,  # noqa: F401
                         SORTES)
from pilote.jetons import PAD

G_PAD, G_QTOK, G_REL, G_ACT, G_HIST, G_NOEUD, G_SAY_DEBUT, G_SAY_JETON, G_SAY_COPIE, G_SORTIE = range(10)
GENRES = 10
QUESTION_MAX = 96
SAY_MAX = 120
POSITIONS = 160
# les traits catégoriels d'un élément (0 = sans) et la taille de leur table
TRAITS = (("nature", 4), ("origine", len(SORTES) + 1), ("rang", 8), ("compte", 8), ("egalite", 3), ("slot", SLOTS_MAX + 2),
          ("parent", SLOTS_MAX + 2), ("second", SLOTS_MAX + 2), ("decision", len(DECISIONS) + 1), ("pas", PAS_MAX + 3),
          ("valeurs", 8), ("genre", 8))
T = {nom: k for k, (nom, _) in enumerate(TRAITS)}
# « genre » (la nature d'une valeur en monde B, `etat.GENRES_DE_VALEUR`) est le dernier trait : un modèle entraîné avant lui se charge
# avec sa table à zéro (`Pilote.charger`), ce qui rend exactement ses sorties d'avant (le trait vaut 0 partout en monde A)


@dataclass
class Sequence:
    """Les éléments d'un état, en listes parallèles, et où trouver ce que les sorties désignent."""
    genre: list
    jeton: list
    pos: list
    ne: list
    say: list
    traits: list
    nom: list
    sac: list
    rel: list
    idx_q: list            # jeton de la question k → indice dans la séquence
    idx_rel: list          # relation k → indice
    idx_act: list          # décision k → indice
    idx_slot: list         # slot k → indice
    idx_say: list          # entrée de phrase p → indice
    idx_sortie: dict = None   # (slot, relation) → indice de la sortie : une relation que ce nœud a dans la base


class Encodeur:
    """Construit la séquence d'éléments d'un enregistrement (une démonstration, `demonstrations.convertir`) ou d'un état vivant.

    `sequence(q, blocs, decisions, fin=None, say_entrees=None)` : la question en jetons, les blocs d'actions exécutées (`Etat.blocs`), le
    nombre de décisions présentées (`decisions` = len(blocs) + 1 : la dernière est celle à prendre), et, pour la phrase, la sorte finale
    et les morceaux déjà écrits ((0, jeton) ou (1, slot))."""

    def __init__(self, descriptifs: list[list[int]]) -> None:
        self.descriptifs = [d[:NOM_MAX] for d in descriptifs]

    def sequence(self, q: list[int], blocs: list, decisions: int, fin: int | None = None,
                 say_entrees: list | None = None, noms_des_slots: list | None = None) -> Sequence:
        s = Sequence(*[[] for _ in range(14)], idx_sortie={})
        vide = [0] * len(TRAITS)

        def ajouter(genre, ne, jeton=PAD, pos=0, say=False, traits=None, nom=(), sac=(), rel=-1):
            s.genre.append(genre)
            s.jeton.append(jeton)
            s.pos.append(min(pos, POSITIONS - 1))
            s.ne.append(ne)
            s.say.append(say)
            s.traits.append(traits or vide)
            s.nom.append(list(nom)[:NOM_MAX])
            s.sac.append(tuple(sac))
            s.rel.append(rel)
            return len(s.genre) - 1
        for k, t in enumerate(q[:QUESTION_MAX]):
            s.idx_q.append(ajouter(G_QTOK, 0, jeton=t, pos=k + 1))
        for d in self.descriptifs:
            s.idx_rel.append(ajouter(G_REL, 0, nom=d))
        noms = []
        for k in range(decisions):
            t = list(vide)
            t[T["pas"]] = k + 1
            s.idx_act.append(ajouter(G_ACT, k, traits=t))
            if k < len(blocs) and k < decisions - 1:
                (sorte, relation, a, b, decision, valeurs), noeuds = blocs[k]
                t = list(vide)
                t[T["origine"]] = sorte + 1
                t[T["decision"]] = decision + 1
                t[T["valeurs"]] = min(valeurs, 6) + 1
                t[T["parent"]] = a + 1 if a >= 0 else 0
                t[T["second"]] = b + 1 if b >= 0 else 0
                t[T["pas"]] = k + 2
                ajouter(G_HIST, k + 1, traits=t, rel=relation)
                for (nature, origine, rel, rang, compte, egal, parent, dispo, nom, *reste) in noeuds:
                    genre = reste[0] if reste else 0
                    t = list(vide)
                    t[T["nature"]] = nature
                    t[T["genre"]] = genre
                    t[T["origine"]] = origine + 1
                    t[T["rang"]] = min(rang, 6) + 1
                    t[T["compte"]] = compte
                    t[T["egalite"]] = egal + 1
                    t[T["slot"]] = len(s.idx_slot) + 1
                    t[T["parent"]] = parent + 1 if parent >= 0 else 0
                    t[T["pas"]] = k + 2
                    slot = len(s.idx_slot)
                    s.idx_slot.append(ajouter(G_NOEUD, k + 1, traits=t, nom=nom, sac=dispo, rel=rel))
                    noms.append((nature, nom, genre))
                    # chaque relation que ce nœud a dans la base est un élément à part (une « sortie ») : le réseau voit ce qui est
                    # permis, et la relation de `follow` se choisit en pointant l'une d'elles
                    for r in dispo:
                        t = list(vide)
                        t[T["parent"]] = slot + 1
                        t[T["pas"]] = k + 2
                        s.idx_sortie[(slot, r)] = ajouter(G_SORTIE, k + 1, traits=t, rel=r)
        if fin is not None:
            ne = decisions - 1
            t = list(vide)
            t[T["origine"]] = fin + 1
            s.idx_say.append(ajouter(G_SAY_DEBUT, ne, pos=1, say=True, traits=t))
            for p, (genre, valeur) in enumerate(say_entrees or []):
                if genre == 0:
                    s.idx_say.append(ajouter(G_SAY_JETON, ne, jeton=valeur, pos=p + 2, say=True))
                else:
                    nature, nom, genre = noms[valeur]
                    t = list(vide)
                    t[T["nature"]] = nature
                    t[T["genre"]] = genre
                    t[T["slot"]] = valeur + 1
                    s.idx_say.append(ajouter(G_SAY_COPIE, ne, pos=p + 2, say=True, traits=t, nom=nom))
        return s


def construire_reseau(vocabulaire: int = 6000, d: int = 256, couches: int = 5, tetes: int = 4, cachee: int | None = None,
                      relations: int = 28):
    """Le réseau (voir le docstring du module). `relations` ne fixe que la taille du sac des relations disponibles d'un nœud (le nombre
    de relations présentées) ; aucune table n'est indexée par relation."""
    import torch
    import torch.nn as nn
    import torch.nn.functional as F
    cachee = cachee or 4 * d

    class Bloc(nn.Module):
        def __init__(self):
            super().__init__()
            self.n1, self.n2 = nn.LayerNorm(d), nn.LayerNorm(d)
            self.qkv = nn.Linear(d, 3 * d, bias=False)
            self.sortie = nn.Linear(d, d, bias=False)
            self.mlp = nn.Sequential(nn.Linear(d, cachee), nn.GELU(), nn.Linear(cachee, d))

        def forward(self, x, masque, cache=None):
            """`cache` : None, ou (K, V) des positions déjà vues ([B, têtes, S', d/têtes]) — alors `masque` est [B, 1, S_x, S' + S_x].
            Rend (x, (K, V) de toutes les positions vues)."""
            B, S, _ = x.shape
            q, k, v = self.qkv(self.n1(x)).view(B, S, 3, tetes, d // tetes).permute(2, 0, 3, 1, 4)
            if cache is not None:
                k, v = torch.cat([cache[0], k], 2), torch.cat([cache[1], v], 2)
            a = F.scaled_dot_product_attention(q, k, v, attn_mask=masque)
            x = x + self.sortie(a.transpose(1, 2).reshape(B, S, d))
            return x + self.mlp(self.n2(x)), (k, v)

    class Reseau(nn.Module):
        def __init__(self):
            super().__init__()
            self.config = dict(vocabulaire=vocabulaire, d=d, couches=couches, tetes=tetes, cachee=cachee, relations=relations)
            self.jeton = nn.Embedding(vocabulaire, d, padding_idx=PAD)
            self.genre = nn.Embedding(GENRES, d)
            self.position = nn.Embedding(POSITIONS, d)
            self.traits = nn.ModuleList(nn.Embedding(n, d) for nom, n in TRAITS if nom not in ("parent", "second"))
            self.index_traits = [k for k, (nom, _) in enumerate(TRAITS) if nom not in ("parent", "second")]
            # le slot parent et le second argument : la MÊME table que le slot, tournée (le réseau peut les apparier par l'attention)
            self.vers_parent = nn.Linear(d, d, bias=False)
            self.vers_second = nn.Linear(d, d, bias=False)
            self.vers_sac = nn.Linear(d, d, bias=False)
            self.vers_rel = nn.Linear(d, d, bias=False)
            self.blocs = nn.ModuleList(Bloc() for _ in range(couches))
            self.norme = nn.LayerNorm(d)
            # les sorties
            self.sorte = nn.Linear(d, len(SORTES))
            self.sorte_q = nn.Embedding(len(SORTES), d)
            noms = ("qa", "ka", "qb", "ab", "qr", "ar", "kr", "qs", "ks", "qe", "se", "ke", "qc", "kc")
            self.proj = nn.ModuleDict({n: nn.Linear(d, d, bias=False) for n in noms})

        # ── l'entrée ──
        def noms_moyens(self, nom):                         # [..., L] → [..., d] : la moyenne des jetons d'un nom
            e = self.jeton(nom)
            m = (nom != PAD).unsqueeze(-1).to(e.dtype)
            return (e * m).sum(-2) / m.sum(-2).clamp(min=1)

        def entree(self, lot):
            x = self.genre(lot["genre"]) + self.jeton(lot["jeton"]) + self.position(lot["pos"])
            tr = lot["traits"]
            for table, k in zip(self.traits, self.index_traits):
                x = x + table(tr[..., k])
            slot = self.traits[self.index_traits.index(T["slot"])]
            x = x + self.vers_parent(slot(tr[..., T["parent"]])) * (tr[..., T["parent"]] > 0).unsqueeze(-1)
            x = x + self.vers_second(slot(tr[..., T["second"]])) * (tr[..., T["second"]] > 0).unsqueeze(-1)
            x = x + self.noms_moyens(lot["nom"])
            descriptifs = self.noms_moyens(lot["descriptifs"])                # [R, d]
            sac = lot["sac"].to(x.dtype)                                         # [B, S, R]
            x = x + self.vers_sac(sac @ descriptifs / sac.sum(-1, keepdim=True).clamp(min=1))
            rel = lot["rel"]
            x = x + self.vers_rel(descriptifs[rel.clamp(min=0)]) * (rel >= 0).unsqueeze(-1)
            return x

        @staticmethod
        def masque_d_attention(lot):
            """[B, 1, S, S] : i voit j si j existe, est né au plus tard au pas de i, et n'est une position de phrase que si i en est une
            aussi et la suit (phrase causale)."""
            ne, say, valide = lot["ne"], lot["say"], lot["genre"] != G_PAD
            S = ne.shape[1]
            m = valide.unsqueeze(1) & (ne.unsqueeze(2) >= ne.unsqueeze(1))
            causal = torch.ones(S, S, dtype=torch.bool, device=ne.device).tril()
            m = m & (~say.unsqueeze(1) | (say.unsqueeze(2) & causal))
            m = m | torch.eye(S, dtype=torch.bool, device=ne.device)           # une ligne de remplissage se voit elle-même
            return m.unsqueeze(1)

        def forward(self, lot, garder: bool = False):
            """H [B, S, d] ; avec `garder`, aussi les clés et valeurs de chaque couche (le cache de la phrase, `pas_de_phrase`)."""
            x = self.entree(lot)
            m = self.masque_d_attention(lot)
            caches = []
            for b in self.blocs:
                x, kv = b(x, m)
                caches.append(kv)
            return (self.norme(x), caches) if garder else self.norme(x)

        def pas_de_phrase(self, lot_nouveau, caches, visibles):
            """Une position de phrase de plus, sans recalculer le reste : `lot_nouveau` décrit les nouveaux éléments ([B, 1]), `caches`
            les clés et valeurs de tout ce qui précède, `visibles` [B, S'] ce que la nouvelle position voit (tout ce qui n'est pas du
            remplissage : l'état entier est né avant la phrase, et la phrase est causale). Rend (h [B, 1, d], caches, visibles)."""
            x = self.entree(lot_nouveau)
            visibles = torch.cat([visibles, torch.ones_like(visibles[:, :1])], 1)
            m = visibles[:, None, None, :]
            nouveaux = []
            for b, kv in zip(self.blocs, caches):
                x, kv = b(x, m, kv)
                nouveaux.append(kv)
            return self.norme(x), nouveaux, visibles

        # ── les sorties ──
        @staticmethod
        def _scores(q, k, masque):
            s = torch.einsum("bad,bsd->bas", q, k) / math.sqrt(q.shape[-1])
            return s.masked_fill(~masque, -1e9)

        def scores_sorte(self, h_act, masque):                   # [B, A, d], [B, A, 7]
            return self.sorte(h_act).masked_fill(~masque, -1e9)

        def scores_a(self, H, h_act, sorte, masque):             # sorte [B, A]
            return self._scores(self.proj["qa"](h_act + self.sorte_q(sorte)), self.proj["ka"](H), masque)

        def scores_b(self, H, h_act, sorte, h_a, masque):
            return self._scores(self.proj["qb"](h_act + self.sorte_q(sorte) + self.proj["ab"](h_a)), self.proj["ka"](H), masque)

        def scores_rel(self, H, h_act, h_a, masque):
            return self._scores(self.proj["qr"](h_act + self.proj["ar"](h_a)), self.proj["kr"](H), masque)

        def scores_debut(self, H, h_act, masque):
            return self._scores(self.proj["qs"](h_act + self.sorte_q.weight[S_RESOLVE]), self.proj["ks"](H), masque)

        def scores_fin(self, H, h_act, h_debut, masque):
            return self._scores(self.proj["qe"](h_act + self.proj["se"](h_debut)), self.proj["ke"](H), masque)

        def scores_phrase(self, H, h_say, masque_copie):
            """[B, P, V + S] : les jetons du vocabulaire (plongements partagés), puis les éléments recopiables (les nœuds)."""
            vocab = h_say @ self.jeton.weight.t()
            copie = self._scores(self.proj["qc"](h_say), self.proj["kc"](H), masque_copie)
            vocab = vocab.clone()
            vocab[..., PAD] = -1e9
            return torch.cat([vocab, copie], -1)

        # ── la perte d'imitation ──
        def perte(self, H, lot):
            """La perte d'une démonstration entière (voir `entrainer.collationner` pour le contenu du lot) : l'entropie croisée de
            chaque choix, sous son masque, moyennée sur tous les choix (décisions et positions de phrase). Rend (perte, détails)."""
            def prendre(idx):                                    # H aux indices [B, A] → [B, A, d]
                return torch.gather(H, 1, idx.clamp(min=0).unsqueeze(-1).expand(-1, -1, H.shape[-1]))
            act = lot["idx_act"]
            va = act >= 0
            h_act = prendre(act)
            sorte = lot["sorte"].clamp(min=0)
            pertes, n = [], 0

            def ce(scores, cible, valide):
                nonlocal n
                if valide.any():
                    l = F.cross_entropy(scores[valide].float(), cible[valide], reduction="sum")
                    pertes.append(l)
                    n_ = int(valide.sum())
                    n += n_
                    return l.detach() / n_
                return torch.zeros((), device=H.device)
            details = {}
            details["sorte"] = ce(self.scores_sorte(h_act, lot["m_sorte"]), sorte, va)
            a, b = lot["a"], lot["b"]
            h_a = prendre(a)
            details["a"] = ce(self.scores_a(H, h_act, sorte, lot["m_a"]), a.clamp(min=0), va & (a >= 0))
            details["b"] = ce(self.scores_b(H, h_act, sorte, h_a, lot["m_b"]), b.clamp(min=0), va & (b >= 0))
            rel = lot["rel_cible"]
            details["rel"] = ce(self.scores_rel(H, h_act, h_a, lot["m_rel"]), rel.clamp(min=0), va & (rel >= 0))
            debut, fin = lot["debut"], lot["fin"]
            details["debut"] = ce(self.scores_debut(H, h_act, lot["m_q"].unsqueeze(1).expand(-1, act.shape[1], -1)),
                                  debut.clamp(min=0), va & (debut >= 0))
            h_debut = prendre(debut)
            details["fin"] = ce(self.scores_fin(H, h_act, h_debut, lot["m_fin"]), fin.clamp(min=0), va & (fin >= 0))
            # la phrase
            idx_say = lot["idx_say"]
            vs = idx_say >= 0
            if vs.any():
                h_say = prendre(idx_say)
                masque_copie = lot["m_noeuds"].unsqueeze(1).expand(-1, idx_say.shape[1], -1)
                logp = F.log_softmax(self.scores_phrase(H, h_say, masque_copie).float(), -1)
                V = self.jeton.num_embeddings
                cible_v = lot["say_vocab"]
                lp_v = torch.gather(logp[..., :V], -1, cible_v.clamp(min=0).unsqueeze(-1)).squeeze(-1)
                lp_c = torch.logsumexp(logp[..., V:].masked_fill(~lot["say_copie"], -1e9), -1)
                lp = torch.where(cible_v >= 0, lp_v, lp_c)
                l = -(lp * vs).sum()
                pertes.append(l)
                n += int(vs.sum())
                details["phrase"] = l.detach() / max(1, int(vs.sum()))
            return sum(pertes) / max(1, n), details

    return Reseau()


def nombre_de_parametres(reseau) -> int:
    return sum(p.numel() for p in reseau.parameters())


# les tailles de la courbe (PLAN-REFLEXION §7 point 4) : d, couches, têtes ; les paramètres comptent tout (plongements compris)
TAILLES = {"02m": dict(d=32, couches=2, tetes=2), "05m": dict(d=64, couches=3, tetes=2), "1m": dict(d=128, couches=4, tetes=4), "5m": dict(d=256, couches=5, tetes=4), "15m": dict(d=384, couches=7, tetes=6),
           "33m": dict(d=512, couches=10, tetes=8)}
