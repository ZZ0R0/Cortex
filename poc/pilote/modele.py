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

from pilote.etat import (A_DEUX_NOEUDS, CALQUE_0, CALQUES_MAX, DECISIONS, ETENDUE_MAX, NOM_MAX, PAS_MAX, S_FOLLOW, S_NOTE,  # noqa: F401
                         S_RESOLVE, SANS, SLOTS_MAX, SORTES, SORTES_D_AVANT, TOUR_MAX)
from pilote.jetons import PAD

G_PAD, G_QTOK, G_REL, G_ACT, G_HIST, G_NOEUD, G_SAY_DEBUT, G_SAY_JETON, G_SAY_COPIE, G_SORTIE = range(10)
# plan 2 (PLAN-REFLEXION §14) : un fait de la conversation, un calque présenté d'avance (une portée), l'élément « sans portée »
G_FAIT, G_CALQUE, G_SANS = 10, 11, 12
GENRES = 13
GENRES_D_AVANT = 10
S_NOTE_VALEUR = len(SORTES)      # la requête du second intervalle de `note` (la valeur) : une ligne de plus dans la table des sortes
QUESTION_MAX = 128           # les jetons de la question lus (la plus longue question de code en a 95 ; relevé de 96 le 28 octobre, §16)
SAY_MAX = 120
POSITIONS = 160
# les traits catégoriels d'un élément (0 = sans) et la taille de leur table
TRAITS = (("nature", 8), ("origine", len(SORTES) + 1), ("rang", 8), ("compte", 8), ("egalite", 3), ("slot", SLOTS_MAX + 2),
          ("parent", SLOTS_MAX + 2), ("second", SLOTS_MAX + 2), ("decision", len(DECISIONS) + 1), ("pas", PAS_MAX + 3),
          ("valeurs", 8), ("genre", 8), ("tour", TOUR_MAX + 2), ("racine", 8), ("drapeaux", 8), ("portee", CALQUES_MAX + 2))
T = {nom: k for k, (nom, _) in enumerate(TRAITS)}
# « genre » (la nature d'une valeur en monde B, `etat.GENRES_DE_VALEUR`) puis les traits du plan 2 (« tour » : l'écart de tour d'un fait
# relu ; « racine » : la racine du calque d'un nœud ; « drapeaux » : a des appelants, des lecteurs, est un calque ; « portee » : la portée
# d'une action) viennent en dernier : un modèle entraîné avant eux se charge avec leurs tables à zéro (`adapter_etat`), ce qui rend
# exactement ses sorties d'avant (ces traits valent 0 partout sur la prose de 2Wiki hors conversation)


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
    idx_sortie: dict = None   # (slot, relation) → indice de la sortie : une relation que ce nœud a dans la base (ou une sortie générique)
    nom2: list = None         # plan 2 : un second nom par élément (le chemin de calque d'un nœud, la valeur d'un fait)
    idx_fait: list = None     # plan 2 : fait k de la conversation → indice
    idx_calque: list = None   # plan 2 : calque présenté j → indice
    idx_sans: int = -1        # plan 2 : l'élément « sans portée »


def deux_noms(jetons) -> tuple:
    """Un nom en jetons, ou deux (§16 : une sortie de la prose, [nom, second nom]) : rend (nom, second nom)."""
    if jetons and isinstance(jetons[0], (list, tuple)):
        return jetons[0], jetons[1]
    return jetons, ()


class Encodeur:
    """Construit la séquence d'éléments d'un enregistrement (une démonstration, `demonstrations.convertir`) ou d'un état vivant.

    `sequence(q, blocs, decisions, fin=None, say_entrees=None)` : la question en jetons, les blocs d'actions exécutées (`Etat.blocs`), le
    nombre de décisions présentées (`decisions` = len(blocs) + 1 : la dernière est celle à prendre), et, pour la phrase, la sorte finale
    et les morceaux déjà écrits ((0, jeton) ou (1, slot))."""

    def __init__(self, descriptifs: list[list[int]]) -> None:
        self.descriptifs = [d[:NOM_MAX] for d in descriptifs]

    def sequence(self, q: list[int], blocs: list, decisions: int, fin: int | None = None,
                 say_entrees: list | None = None, noms_des_slots: list | None = None, faits: list | None = None,
                 calques: list | None = None) -> Sequence:
        """Plan 2 : `faits` — les faits de la conversation présentés (`Etat.faits_blocs`), chacun un élément `G_FAIT` né au pas 0 ;
        `calques` — les calques présentés d'avance comme portées (`Etat.calques_blocs`, une base à calques seulement), précédés de l'élément
        « sans portée ». Sans eux (la prose de 2Wiki hors conversation), la séquence est exactement celle d'avant."""
        s = Sequence(*[[] for _ in range(14)], idx_sortie={}, nom2=[], idx_fait=[], idx_calque=[])
        vide = [0] * len(TRAITS)

        def ajouter(genre, ne, jeton=PAD, pos=0, say=False, traits=None, nom=(), sac=(), rel=-1, nom2=()):
            s.genre.append(genre)
            s.jeton.append(jeton)
            s.pos.append(min(pos, POSITIONS - 1))
            s.ne.append(ne)
            s.say.append(say)
            s.traits.append(traits or vide)
            s.nom.append(list(nom)[:NOM_MAX])
            s.sac.append(tuple(sac))
            s.rel.append(rel)
            s.nom2.append(list(nom2)[-NOM_MAX:])
            return len(s.genre) - 1
        for k, t in enumerate(q[:QUESTION_MAX]):
            s.idx_q.append(ajouter(G_QTOK, 0, jeton=t, pos=k + 1))
        for d in self.descriptifs:
            s.idx_rel.append(ajouter(G_REL, 0, nom=d))
        if calques is not None:
            s.idx_sans = ajouter(G_SANS, 0)
            for racine, jetons in calques:
                t = list(vide)
                t[T["racine"]] = racine
                s.idx_calque.append(ajouter(G_CALQUE, 0, traits=t, nom=jetons))
        for (origine, ecart, rang, rel, cle, valeur) in faits or ():
            t = list(vide)
            t[T["origine"]] = origine + 1
            t[T["tour"]] = min(ecart, TOUR_MAX) + 1
            t[T["rang"]] = min(rang, 6) + 1
            s.idx_fait.append(ajouter(G_FAIT, 0, traits=t, nom=cle, rel=rel, nom2=valeur))
        noms = []
        for k in range(decisions):
            t = list(vide)
            t[T["pas"]] = k + 1
            s.idx_act.append(ajouter(G_ACT, k, traits=t))
            if k < len(blocs) and k < decisions - 1:
                (sorte, relation, a, b, decision, valeurs, *plus), noeuds = blocs[k]
                portee, nom_h = plus if plus else (-1, [])
                t = list(vide)
                t[T["origine"]] = sorte + 1
                t[T["decision"]] = decision + 1
                t[T["valeurs"]] = min(valeurs, 6) + 1
                # `a` est un slot, ou pour `recall` l'indice d'un fait présenté (une conversation en a plus de 64 : borné à la table du trait,
                # la valeur exacte reste lue par le pointeur ; avant le §16.8, aucune démonstration n'avait dépassé 64)
                t[T["parent"]] = min(a + 1, SLOTS_MAX + 1) if a >= 0 else 0
                t[T["second"]] = min(b + 1, SLOTS_MAX + 1) if b >= 0 else portee + 1 if 0 <= portee < CALQUE_0 else 0
                t[T["portee"]] = 1 if portee == SANS else 2 + portee - CALQUE_0 if portee >= CALQUE_0 else 0
                t[T["pas"]] = k + 2
                n1, n2 = deux_noms(nom_h)
                ajouter(G_HIST, k + 1, traits=t, rel=relation, nom=n1, nom2=n2)
                for (nature, origine, rel, rang, compte, egal, parent, dispo, nom, *reste) in noeuds:
                    genre = reste[0] if reste else 0
                    chemin, racine, generiques, drapeaux, est_calque, tour = reste[1:7] if len(reste) > 1 else ((), 0, (), 0, 0, 0)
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
                    t[T["racine"]] = racine
                    t[T["drapeaux"]] = drapeaux | (4 if est_calque else 0)
                    t[T["tour"]] = min(tour, TOUR_MAX) + 1 if tour else 0
                    slot = len(s.idx_slot)
                    s.idx_slot.append(ajouter(G_NOEUD, k + 1, traits=t, nom=nom, sac=dispo, rel=rel, nom2=chemin))
                    noms.append((nature, nom, genre))
                    # chaque relation que ce nœud a dans la base est un élément à part (une « sortie ») : le réseau voit ce qui est
                    # permis, et la relation de `follow` se choisit en pointant l'une d'elles
                    for r in dispo:
                        t = list(vide)
                        t[T["parent"]] = slot + 1
                        t[T["pas"]] = k + 2
                        s.idx_sortie[(slot, r)] = ajouter(G_SORTIE, k + 1, traits=t, rel=r)
                    # plan 2 : une sortie générique (`exits` de takalaya) est présentée par son nom en jetons
                    for g, jetons in generiques:
                        t = list(vide)
                        t[T["parent"]] = slot + 1
                        t[T["pas"]] = k + 2
                        n1, n2 = deux_noms(jetons)
                        s.idx_sortie[(slot, g)] = ajouter(G_SORTIE, k + 1, traits=t, nom=n1, nom2=n2)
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
            self.vers_nom2 = nn.Linear(d, d, bias=False)              # plan 2 : le second nom (chemin de calque, valeur d'un fait)
            self.blocs = nn.ModuleList(Bloc() for _ in range(couches))
            self.norme = nn.LayerNorm(d)
            # les sorties
            self.sorte = nn.Linear(d, len(SORTES))
            self.sorte_q = nn.Embedding(len(SORTES) + 1, d)            # + la requête du second intervalle de `note`
            # « s2 » : le second intervalle sachant le premier ; « qp », « ap », « kp » : la portée (plan 2)
            noms = ("qa", "ka", "qb", "ab", "qr", "ar", "kr", "qs", "ks", "qe", "se", "ke", "qc", "kc", "s2", "qp", "ap", "kp")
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
            if "nom2" in lot:
                x = x + self.vers_nom2(self.noms_moyens(lot["nom2"]))
            descriptifs = self.noms_moyens(lot["descriptifs"])                # [R, d]
            sac = lot["sac"].to(x.dtype)                                         # [B, S, R]
            x = x + self.vers_sac(sac @ descriptifs / sac.sum(-1, keepdim=True).clamp(min=1))
            rel = lot["rel"]
            if descriptifs.shape[0]:            # un pilote sans table (§16) n'a aucune relation présentée : rien à lire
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

        def scores_debut(self, H, h_act, masque, sorte=None):
            """Le début d'un intervalle de la question (ou un slot de texte, pour `resolve`) ; `sorte` [B, A] : `resolve` par défaut, ou
            `note` (la clé)."""
            q = h_act + (self.sorte_q.weight[S_RESOLVE] if sorte is None else self.sorte_q(sorte))
            return self._scores(self.proj["qs"](q), self.proj["ks"](H), masque)

        def scores_debut2(self, H, h_act, h_fin, masque):
            """Le début du second intervalle de `note` (la valeur), sachant la fin du premier (la clé)."""
            q = h_act + self.sorte_q.weight[S_NOTE_VALEUR] + self.proj["s2"](h_fin)
            return self._scores(self.proj["qs"](q), self.proj["ks"](H), masque)

        def scores_portee(self, H, h_act, sorte, h_x, masque):
            """La portée d'une action (plan 2) : « sans portée », un calque présenté, ou un slot qui est un calque ; sachant la sorte et
            l'argument (le slot de `callers` / `readers` / `facts`, ou la fin de l'intervalle de `resolve`)."""
            return self._scores(self.proj["qp"](h_act + self.sorte_q(sorte) + self.proj["ap"](h_x)), self.proj["kp"](H), masque)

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
            m_debut = lot["m_q"].unsqueeze(1).expand(-1, act.shape[1], -1)
            if "m_src" in lot:
                m_debut = m_debut | lot["m_src"]
            details["debut"] = ce(self.scores_debut(H, h_act, m_debut, sorte if "m_src" in lot else None),
                                  debut.clamp(min=0), va & (debut >= 0))
            h_debut = prendre(debut)
            details["fin"] = ce(self.scores_fin(H, h_act, h_debut, lot["m_fin"]), fin.clamp(min=0), va & (fin >= 0))
            if "portee" in lot:                  # plan 2 : le second intervalle de `note`, la portée
                debut2, fin2 = lot["debut2"], lot["fin2"]
                h_fin = prendre(fin)
                details["debut2"] = ce(self.scores_debut2(H, h_act, h_fin, lot["m_q"].unsqueeze(1).expand(-1, act.shape[1], -1)),
                                       debut2.clamp(min=0), va & (debut2 >= 0))
                details["fin2"] = ce(self.scores_fin(H, h_act, prendre(debut2), lot["m_fin2"]), fin2.clamp(min=0), va & (fin2 >= 0))
                portee = lot["portee"]
                h_x = torch.where((a >= 0).unsqueeze(-1), h_a, h_fin)
                details["portee"] = ce(self.scores_portee(H, h_act, sorte, h_x, lot["m_portee"]), portee.clamp(min=0),
                                       va & (portee >= 0))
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


def adapter_etat(reseau, etat: dict) -> dict:
    """L'état sauvé d'un modèle d'avant le plan 2 rendu chargeable dans le réseau d'aujourd'hui, sans rien changer à ses sorties sur la
    prose de 2Wiki hors conversation (le témoin, `tests/test_pilote_calques.py`) :
    - les tables qui ont grandi (les genres d'éléments, les natures, les origines ; les sortes et leurs requêtes) gardent leurs lignes, les
      lignes neuves sont à zéro — et le biais d'une sorte neuve à −10⁴ : un modèle d'avant ne la choisit jamais ;
    - les tables et projections neuves (les traits « genre », « tour », « racine », « drapeaux », « portee » ; le second nom ; les têtes de
      portée et du second intervalle) sont à zéro : leurs entrées valent 0 sur la prose, et leurs sorties ne sont jamais demandées.
    Rend l'état complet (`load_state_dict(…, strict=True)` l'accepte)."""
    import torch
    cible = reseau.state_dict()
    sortie = {}
    for k, v in cible.items():
        if k not in etat:
            sortie[k] = torch.zeros_like(v)
            continue
        x = etat[k]
        if x.shape == v.shape:
            sortie[k] = x
            continue
        if x.dim() != v.dim() or x.shape[1:] != v.shape[1:] or x.shape[0] > v.shape[0]:
            raise RuntimeError(f"{k} : forme sauvée {tuple(x.shape)}, attendue {tuple(v.shape)}")
        y = torch.zeros_like(v)
        y[:x.shape[0]] = x
        if k == "sorte.bias":
            y[x.shape[0]:] = -1e4
        sortie[k] = y
    inattendus = sorted(set(etat) - set(cible))
    if inattendus:
        raise RuntimeError(f"paramètres inattendus : {inattendus}")
    return sortie


def nombre_de_parametres(reseau) -> int:
    return sum(p.numel() for p in reseau.parameters())


# les tailles de la courbe (PLAN-REFLEXION §7 point 4) : d, couches, têtes ; les paramètres comptent tout (plongements compris)
TAILLES = {"02m": dict(d=32, couches=2, tetes=2), "05m": dict(d=64, couches=3, tetes=2), "1m": dict(d=128, couches=4, tetes=4), "5m": dict(d=256, couches=5, tetes=4), "15m": dict(d=384, couches=7, tetes=6),
           "33m": dict(d=512, couches=10, tetes=8)}
