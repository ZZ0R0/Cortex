"""Le modèle d'interaction : un seul réseau qui lit la question, écrit ses requêtes à takalaya, lit les résultats et écrit la phrase
de réponse (PLAN-AGENT §6, décision de l'utilisateur du 27 octobre 2026 : il remplace le marcheur et l'interface générative ; taille
minimale, entraîné de zéro, pas de préentraînement).

À quoi ça sert : le flux d'une réponse est un texte où les requêtes et leurs résultats sont des segments balisés —

    <user> Who is the mother of the director of film Polish-Russian War (Film)? </user>
    <q> resolve Polish-Russian War (Film) </q> <r> #317 Polish-Russian War </r>
    <q> follow #317 director </q> <r> #57 Xawery Żuławski (3) </r>
    <q> follow #57 mother </q> <r> #80 Małgorzata Braunek (2) </r>
    <say> The director of Polish-Russian War is Xawery Żuławski, whose mother is Małgorzata Braunek. </say>

Le réseau écrit ce qui est entre `<q>` et `</q>` et entre `<say>` et `</say>` ; ce qui est entre `<r>` et `</r>` est écrit par takalaya
(`requetes.Executeur`) pendant la génération, et la perte d'entraînement ne porte jamais dessus (ni sur la question) : le modèle n'apprend
aucun fait, il apprend à demander et à dire.

- **Le tokeniseur** : BPE au niveau de l'octet (bibliothèque `tokenizers`), les balises en jetons spéciaux, les chiffres découpés un par un
  (`#81234` → `#` `8` `1` `2` `3` `4` : recopier un id lu dans `<r>` vers la requête suivante est une copie de chiffres, que l'attention
  apprend sans avoir à connaître les nombres).
- **Le réseau** : un transformeur décodeur (normalisation avant chaque bloc, positions rotatives RoPE, `scaled_dot_product_attention`),
  plongements partagés avec la projection de sortie.
- **La génération** (`Interacteur.repondre`) : par lots, gloutonne, avec cache des clés et valeurs. Un segment de génération s'arrête sur
  `</q>` (la requête est exécutée, `<r> … </r>` est ajouté au texte, le texte entier est re-tokenisé — c'est la garantie que le flux vu à
  l'inférence se découpe comme celui de l'entraînement) ou sur `</say>` (fin). Les jetons `<r>`, `</r>`, `<user>`, `</user>` sont interdits
  au réseau : il ne peut pas écrire de résultat.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
CHEMIN_MODELE = RACINE_POC / "data" / "modeles" / "interaction.pt"
CHEMIN_TOKENISEUR = RACINE_POC / "data" / "modeles" / "interaction.tokeniseur.json"

SPECIAUX = ["<pad>", "<user>", "</user>", "<q>", "</q>", "<r>", "</r>", "<say>", "</say>"]
PAD = 0
TAILLE_VOCABULAIRE = 16000
LONGUEUR_MAX = 640
PALIERS = (96, 160, 224, 288, 352, 416, 480, 544)   # les longueurs de cache lues par les graphes de décodage (`Interacteur._capturer`)


def fixer_pres_de_la_carte() -> list[int]:
    """Fixe le fil courant (et les fils qu'il lancera ensuite) sur les cœurs du nœud NUMA de la carte graphique : sur cette machine, la
    carte est sur le nœud 1 (`/sys/bus/pci/devices/0000:af:00.0/numa_node`), fils 20–39 et 60–79 ; la mémoire lue loin de son nœud coûte
    +27 à +34 % (second audit d'optimisation §1.3). À appeler au début du programme, avant de lancer des fils. Ne change aucun résultat.
    Rend les cœurs retenus (rien si la carte ou le nœud ne se lisent pas)."""
    import glob
    import os
    for dossier in sorted(glob.glob("/sys/bus/pci/drivers/nvidia/0000:*")):
        try:
            noeud = int(open(f"{dossier}/numa_node").read())
            liste = open(f"/sys/devices/system/node/node{noeud}/cpulist").read().strip()
        except (OSError, ValueError):
            continue
        coeurs = []
        for morceau in liste.split(","):
            a, _, b = morceau.partition("-")
            coeurs += list(range(int(a), int(b or a) + 1))
        coeurs = [c for c in coeurs if c in os.sched_getaffinity(0)]
        if coeurs:
            os.sched_setaffinity(0, coeurs)
            return coeurs
    return []


def apprendre_tokeniseur(textes, chemin: Path = CHEMIN_TOKENISEUR, taille: int = TAILLE_VOCABULAIRE):
    """Apprend le BPE au niveau de l'octet (chiffres un par un, balises spéciales) sur un itérable de textes ; l'écrit en JSON."""
    from tokenizers import Tokenizer, decoders, models, pre_tokenizers, trainers
    tok = Tokenizer(models.BPE(unk_token=None))
    tok.pre_tokenizer = pre_tokenizers.Sequence([pre_tokenizers.Digits(individual_digits=True),
                                                 pre_tokenizers.ByteLevel(add_prefix_space=False)])
    tok.decoder = decoders.ByteLevel()
    entraineur = trainers.BpeTrainer(vocab_size=taille, special_tokens=SPECIAUX, min_frequency=2,
                                     initial_alphabet=pre_tokenizers.ByteLevel.alphabet())
    tok.train_from_iterator(textes, entraineur)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    tok.save(str(chemin))
    return tok


def charger_tokeniseur(chemin: Path = CHEMIN_TOKENISEUR):
    from tokenizers import Tokenizer
    return Tokenizer.from_file(str(chemin))


def masque_de_perte(ids: list[int], tok) -> list[int]:
    """1 pour les jetons que le réseau doit écrire — de `<q>` à `</q>` et de `<say>` à `</say>`, balises comprises —, 0 pour la question
    et les résultats de takalaya. Exemple : `<user> … </user> <q> resolve X </q> <r> #1 X </r> <say> … </say>` → 0 sur `<user> … </user>`
    et `<r> … </r>`, 1 ailleurs."""
    q, fq, say, fsay = (tok.token_to_id(t) for t in ("<q>", "</q>", "<say>", "</say>"))
    sortie, dedans = [], False
    for i in ids:
        if i in (q, say):
            dedans = True
        sortie.append(1 if dedans else 0)
        if i in (fq, fsay):
            dedans = False
    return sortie


# ── la fenêtre (plan 2, PLAN-REFLEXION §13) ──
# Le modèle lit au plus `LONGUEUR_MAX - 200` jetons de contexte (200 : la place de ce qu'il écrit). Avant le plan 2, un texte plus long
# était coupé par la gauche : la question sortait la première. Désormais, quand le tour en cours dépasse la fenêtre, ce sont les échanges
# les plus anciens du tour (`<q> … </q> <r> … </r>`, chacun en entier) qui sortent ; la question (`<user> … </user>`) reste toujours. Un
# tour qui tient dans la fenêtre est lu tel quel, comme avant (les sorties de 2Wiki ne changent pas). Les tours précédents d'une
# conversation ne sont jamais dans la fenêtre : ils sont dans le calque de la conversation (`intellect/conversation.py`).
ECHANGE = re.compile(r"<q>.*?</q>\s*<r>.*?</r>\s*", re.S)


def fenetre_du_texte(tok, texte: str, fenetre_max: int) -> list[int]:
    """Les jetons que le modèle lit pour ce texte (voir le commentaire au-dessus). Exemple : une question de code de 7 échanges, 520
    jetons, fenêtre 440 → la question, puis les échanges 2 à 7 (le premier, `resolve poc/…`, est sorti)."""
    ids = tok.encode(texte).ids
    if len(ids) <= fenetre_max:
        return ids
    m = re.match(r"(.*?</user>\s*)", texte, re.S)
    if not m:
        return ids[-fenetre_max:]
    tete, reste = m.group(1), texte[m.end():]
    echanges = list(ECHANGE.finditer(reste))
    for k in range(1, len(echanges) + 1):
        debut = echanges[k - 1].end()
        ids = tok.encode(tete + reste[debut:]).ids
        if len(ids) <= fenetre_max:
            return ids
    return ids[-fenetre_max:]


def construire_reseau(vocabulaire: int = TAILLE_VOCABULAIRE, d: int = 512, couches: int = 8, tetes: int = 8, cachee: int = 2048,
                      abandon: float = 0.1):
    """Le transformeur décodeur (voir le docstring du module). `forward(ids, positions, masque_cles, caches=None)` → logits ; avec `caches`
    (une liste par couche de {k, v}), un pas incrémental."""
    import torch
    import torch.nn as nn
    import torch.nn.functional as F

    dt = d // tetes

    tables_rope: dict = {}

    def angles_rope(positions):
        """Les cosinus et sinus des positions rotatives (Su et al., 2021) pour positions [B, T] : [B, 1, T, dt/2] chacun, en float32.
        Lus dans une table calculée une fois par appareil (positions 0…1 023) et partagés par les couches (D5 de l'audit : avant, recalculés
        16 fois par passage ; 4,7 % du temps de la carte à l'entraînement). La table est calculée par les mêmes opérations que l'ancien
        calcul (position × fréquence, puis cos / sin en float32) : mêmes valeurs au bit près."""
        moitie = dt // 2
        if positions.device not in tables_rope:
            freq = 1.0 / (10000 ** (torch.arange(0, moitie, device=positions.device, dtype=torch.float32) / moitie))
            angles = torch.arange(1024, device=positions.device).float()[:, None] * freq[None, :]
            tables_rope[positions.device] = (angles.cos(), angles.sin())
        cos, sin = tables_rope[positions.device]
        return cos[positions][:, None], sin[positions][:, None]

    def rope(x, cos_sin):
        """La rotation de x [B, H, T, dt] par les angles de `angles_rope`."""
        moitie = dt // 2
        cos, sin = cos_sin[0].to(x.dtype), cos_sin[1].to(x.dtype)
        x1, x2 = x[..., :moitie], x[..., moitie:]
        return torch.cat([x1 * cos - x2 * sin, x1 * sin + x2 * cos], dim=-1)

    class Bloc(nn.Module):
        def __init__(self):
            super().__init__()
            self.n1 = nn.LayerNorm(d)
            self.qkv = nn.Linear(d, 3 * d)
            self.proj = nn.Linear(d, d)
            self.n2 = nn.LayerNorm(d)
            self.ffn = nn.Sequential(nn.Linear(d, cachee), nn.GELU(), nn.Linear(cachee, d))
            self.abandon = nn.Dropout(abandon)

        def forward(self, x, cos_sin, masque, cache=None):
            """`masque` None : attention causale pure (`is_causal`, le noyau « flash » : l'entraînement, D8 de l'audit)."""
            B, T, _ = x.shape
            q, k, v = self.qkv(self.n1(x)).view(B, T, 3, tetes, dt).permute(2, 0, 3, 1, 4)
            q, k = rope(q, cos_sin), rope(k, cos_sin)
            if cache is not None:
                if "k" in cache:
                    k = torch.cat([cache["k"], k], dim=2)
                    v = torch.cat([cache["v"], v], dim=2)
                cache["k"], cache["v"] = k, v
            p = abandon if self.training else 0.0
            if masque is None:
                y = F.scaled_dot_product_attention(q, k, v, is_causal=True, dropout_p=p)
            else:
                y = F.scaled_dot_product_attention(q, k, v, attn_mask=masque, dropout_p=p)
            x = x + self.abandon(self.proj(y.transpose(1, 2).reshape(B, T, d)))
            return x + self.abandon(self.ffn(self.n2(x)))

    class Reseau(nn.Module):
        def __init__(self):
            super().__init__()
            self.config = {"vocabulaire": vocabulaire, "d": d, "couches": couches, "tetes": tetes, "cachee": cachee, "abandon": abandon}
            self.plongement = nn.Embedding(vocabulaire, d, padding_idx=PAD)
            self.blocs = nn.ModuleList([Bloc() for _ in range(couches)])
            self.n_fin = nn.LayerNorm(d)
            self.abandon = nn.Dropout(abandon)
            nn.init.normal_(self.plongement.weight, std=0.02)

        def corps(self, ids, positions=None, masque_cles=None, caches=None):
            """Les états cachés après la dernière couche, avant la normalisation finale : [B, T, d]. Sans positions, sans masque et sans
            cache (l'entraînement) : attention causale pure."""
            B, T = ids.shape
            if positions is None:
                positions = torch.arange(T, device=ids.device)[None].expand(B, T)
            if caches is None and masque_cles is None:
                masque = None
            else:
                passe = 0 if caches is None or "k" not in caches[0] else caches[0]["k"].shape[2]
                causal = torch.ones(T, passe + T, dtype=torch.bool, device=ids.device).tril(diagonal=passe)
                masque = causal[None, None]
                if masque_cles is not None:
                    # un jeton de remplissage (à gauche, à l'inférence) ne voit que lui-même : sinon sa ligne d'attention est vide, sa
                    # sortie vaut NaN, et ce NaN passe dans le cache des couches suivantes (0 × NaN = NaN)
                    soi = torch.zeros(T, passe + T, dtype=torch.bool, device=ids.device)
                    soi[torch.arange(T, device=ids.device), passe + torch.arange(T, device=ids.device)] = True
                    masque = (masque & masque_cles[:, None, None, :]) | soi[None, None]
            cos_sin = angles_rope(positions)
            x = self.abandon(self.plongement(ids))
            for k, bloc in enumerate(self.blocs):
                x = bloc(x, cos_sin, masque, None if caches is None else caches[k])
            return x

        def tete(self, x):
            """La projection de sortie (plongements partagés) : x [..., d] → logits [..., V]."""
            return self.n_fin(x) @ self.plongement.weight.T

        def forward(self, ids, positions=None, masque_cles=None, caches=None, dernier_seulement: bool = False, sorties=None):
            """ids [B, T] ; positions [B, T] (défaut 0…T−1) ; masque_cles [B, Tk] vrai = jeton réel (défaut : pas de remplissage) ;
            sans cache : attention causale sur la suite ; avec cache : les T jetons voient le cache et sont causaux entre eux.
            `dernier_seulement` : les logits du dernier jeton seulement, [B, 1, V] ; `sorties` [B, T] booléen : les logits des seuls jetons
            marqués, [N, V] (l'entraînement : les jetons comptés par la perte, D7 de l'audit)."""
            x = self.corps(ids, positions, masque_cles, caches)
            if dernier_seulement:          # à l'inférence, seul le dernier jeton prédit : [B, 1, V] au lieu de [B, T, V]
                x = x[:, -1:]
            if sorties is not None:
                x = x[sorties]
            return self.tete(x)

    return Reseau()


def nombre_de_parametres(reseau) -> int:
    return sum(p.numel() for p in reseau.parameters())


REQUETE_DANS_LE_TEXTE = re.compile(r"<q>(.*?)</q>", re.S)


@dataclass
class Conversation:
    """Une réponse en cours : le texte du flux, la session de l'exécuteur, les requêtes faites, la phrase finale."""
    texte: str
    session: object
    requetes: list[tuple[str, str]] = field(default_factory=list)
    resultats: list = field(default_factory=list)       # les `requetes.Resultat` (pour les faits lus : le juge de fidélité)
    mal_formees: int = 0
    say: str | None = None
    fini: bool = False


class Moteur:
    """Le décodage d'un groupe de `places` conversations sur la carte : son cache des clés et valeurs (alloué une fois), ce que chaque
    place y a (`en_cache`), ses tampons fixes et ses graphes CUDA. `Interacteur.repondre` en fait tourner deux en alternance (§9.9)."""

    def __init__(self, reseau, interdits: list[int], appareil: str, places: int, pas_par_lecture: int, avec_graphe: bool = True) -> None:
        import torch
        self.reseau, self.interdits, self.appareil, self.avec_graphe = reseau, interdits, appareil, avec_graphe
        cfg = self.reseau.config
        self.places = places
        self.pas_par_lecture = pas_par_lecture
        self.h, self.dt = cfg["tetes"], cfg["d"] // cfg["tetes"]
        self.longueur_cache = LONGUEUR_MAX + pas_par_lecture + 1
        self.colonne_libre = self.longueur_cache - 1           # où une place vide écrit (jamais lue par une conversation)
        dtype = torch.bfloat16 if self.appareil == "cuda" else torch.float32
        forme = (len(self.reseau.blocs), places, self.h, self.longueur_cache, self.dt)
        self.cache_k = torch.zeros(forme, dtype=dtype, device=self.appareil)
        self.cache_v = torch.zeros(forme, dtype=dtype, device=self.appareil)
        self.en_cache: list[list[int]] = [[] for _ in range(places)]   # les jetons dont la place a les clés et valeurs, positions 0…n−1
        # les positions rotatives calculées une fois, par les mêmes opérations que `rope` (mêmes valeurs, au bit près)
        moitie = self.dt // 2
        freq = 1.0 / (10000 ** (torch.arange(0, moitie, device=self.appareil, dtype=torch.float32) / moitie))
        angles = torch.arange(self.longueur_cache, device=self.appareil).float()[:, None] * freq[None, :]
        self.cos_table, self.sin_table = angles.cos(), angles.sin()
        self.colonnes = torch.arange(self.longueur_cache, device=self.appareil)
        self.toutes_places = torch.arange(places, device=self.appareil)
        self.interdits_carte = torch.tensor(self.interdits, device=self.appareil)
        # les tampons fixes du graphe : le dernier jeton et la position de chaque place, les places actives, les jetons lus
        self.g_derniers = torch.zeros(places, dtype=torch.long, device=self.appareil)
        self.g_pos = torch.full((places,), self.colonne_libre, dtype=torch.long, device=self.appareil)
        self.g_actif = torch.zeros(places, dtype=torch.bool, device=self.appareil)
        self.g_tampon = torch.zeros((places, pas_par_lecture), dtype=torch.long, device=self.appareil)
        self.graphe = None
        if self.appareil == "cuda" and self.avec_graphe:
            self._capturer()

    def _lecture(self, longueur: int) -> None:
        """`pas_par_lecture` pas de décodage depuis les tampons fixes (`g_derniers`, `g_pos`, `g_actif`) ; les jetons dans `g_tampon`."""
        import torch
        for i in range(self.pas_par_lecture):
            suivant = self._pas(self.g_derniers, self.g_pos, longueur)
            self.g_tampon[:, i] = suivant
            self.g_derniers.copy_(suivant)
            self.g_pos.copy_(torch.where(self.g_actif, self.g_pos + 1, self.g_pos))

    def _capturer(self) -> None:
        """Enregistre une lecture (`_lecture`) dans un graphe CUDA, un graphe par palier de longueur du cache lue (`PALIERS`) : les ~1 600
        lancements de noyaux de `pas_par_lecture` pas deviennent un seul rejeu, et l'attention ne lit que les colonnes du palier. Les mêmes
        noyaux, dans le même ordre : les mêmes nombres (une colonne masquée ajoute un zéro exact à la somme de l'attention). L'autocast
        tourne sans son cache de poids convertis (sinon le graphe garderait l'adresse de copies libérées à la sortie du contexte) : chaque
        rejeu reconvertit les poids en bf16, la même conversion."""
        import torch
        self.graphes = {}
        reserve = None
        with torch.no_grad(), torch.autocast(device_type="cuda", dtype=torch.bfloat16, cache_enabled=False):
            for palier in sorted({min(p, self.longueur_cache) for p in PALIERS} | {self.longueur_cache}, reverse=True):
                flux = torch.cuda.Stream()
                flux.wait_stream(torch.cuda.current_stream())
                with torch.cuda.stream(flux):
                    for _ in range(2):
                        self._lecture(palier)
                torch.cuda.current_stream().wait_stream(flux)
                g = torch.cuda.CUDAGraph()
                with torch.cuda.graph(g, pool=reserve):
                    self._lecture(palier)
                reserve = g.pool()
                self.graphes[palier] = g
        self.graphe = True
        self.g_pos.fill_(self.colonne_libre)        # la capture n'a écrit que dans la colonne libre (aucune place active)
        self.en_cache = [[] for _ in range(self.places)]

    def _rejouer(self, longueur: int) -> None:
        """Le graphe du plus petit palier qui couvre `longueur` colonnes."""
        palier = min(p for p in self.graphes if p >= longueur)
        self.graphes[palier].replay()

    def _rope(self, x, positions):
        """x [B, H, T, dt], positions [B, T] : la rotation de `construire_reseau.rope`, lue dans la table."""
        import torch
        moitie = self.dt // 2
        cos = self.cos_table[positions][:, None].to(x.dtype)
        sin = self.sin_table[positions][:, None].to(x.dtype)
        x1, x2 = x[..., :moitie], x[..., moitie:]
        return torch.cat([x1 * cos - x2 * sin, x1 * sin + x2 * cos], dim=-1)

    def _logits(self, x):
        r = self.reseau
        return r.n_fin(x) @ r.plongement.weight.T

    def _choisir(self, logits):
        logits = logits.float()
        logits.index_fill_(1, self.interdits_carte, -1e9)
        return logits.argmax(-1)

    def _pas(self, derniers, positions, longueur):
        """Un pas de décodage sur TOUTES les places : chaque place lit son dernier jeton à sa position, écrit ses clés et valeurs dans le
        cache, et rend le jeton suivant (glouton). `longueur` : les colonnes du cache lues (au moins la plus grande position + 1)."""
        import torch.nn.functional as F
        r = self.reseau
        P = self.places
        x = r.plongement(derniers[:, None])
        pos = positions[:, None]
        masque = (self.colonnes[None, :longueur] <= positions[:, None])[:, None, None, :]
        for l, bloc in enumerate(r.blocs):
            q, k, v = bloc.qkv(bloc.n1(x)).view(P, 1, 3, self.h, self.dt).permute(2, 0, 3, 1, 4)
            q, k = self._rope(q, pos), self._rope(k, pos)
            self.cache_k[l][self.toutes_places, :, positions] = k[:, :, 0]
            self.cache_v[l][self.toutes_places, :, positions] = v[:, :, 0]
            y = F.scaled_dot_product_attention(q, self.cache_k[l][:, :, :longueur], self.cache_v[l][:, :, :longueur], attn_mask=masque)
            x = x + bloc.proj(y.transpose(1, 2).reshape(P, 1, -1))
            x = x + bloc.ffn(bloc.n2(x))
        return self._choisir(self._logits(x)[:, -1])

    def _preremplir(self, places: list[int], fenetres: list[list[int]]) -> list[int]:
        """Met dans le cache des `places` les jetons de leur fenêtre qui n'y sont pas déjà (après le plus long préfixe commun avec
        `en_cache` : les clés et valeurs d'un jeton ne dépendent que des jetons qui le précèdent et de sa position) ; rend le premier
        jeton généré pour chacune."""
        import torch
        import torch.nn.functional as F
        r = self.reseau
        debuts, suffixes = [], []
        for p, w in zip(places, fenetres):
            c = self.en_cache[p]
            n = 0
            borne = min(len(c), len(w) - 1)             # le dernier jeton de la fenêtre repasse toujours : il donne le jeton suivant
            while n < borne and c[n] == w[n]:
                n += 1
            debuts.append(n)
            suffixes.append(w[n:])
            self.en_cache[p] = list(w)
        B, T = len(places), max(len(s) for s in suffixes)
        ids = torch.full((B, T), PAD, dtype=torch.long)
        valides = torch.zeros((B, T), dtype=torch.bool)
        for b, s in enumerate(suffixes):
            ids[b, :len(s)] = torch.tensor(s)
            valides[b, :len(s)] = True
        ids, valides = ids.to(self.appareil), valides.to(self.appareil)
        d = torch.tensor(debuts, device=self.appareil)
        n_val = torch.tensor([len(s) for s in suffixes], device=self.appareil)
        positions = (d[:, None] + torch.arange(T, device=self.appareil)[None]).clamp(max=self.colonne_libre)
        longueur = max(a + len(s) for a, s in zip(debuts, suffixes))
        masque = (self.colonnes[None, None, :longueur] <= positions[:, :, None])[:, None]
        pl = torch.tensor(places, device=self.appareil)
        bi, ti = valides.nonzero(as_tuple=True)
        x = r.plongement(ids)
        for l, bloc in enumerate(r.blocs):
            q, k, v = bloc.qkv(bloc.n1(x)).view(B, T, 3, self.h, self.dt).permute(2, 0, 3, 1, 4)
            q, k = self._rope(q, positions), self._rope(k, positions)
            self.cache_k[l][pl[bi], :, positions[bi, ti]] = k[bi, :, ti]
            self.cache_v[l][pl[bi], :, positions[bi, ti]] = v[bi, :, ti]
            y = F.scaled_dot_product_attention(q, self.cache_k[l][pl, :, :longueur], self.cache_v[l][pl, :, :longueur], attn_mask=masque)
            x = x + bloc.proj(y.transpose(1, 2).reshape(B, T, -1))
            x = x + bloc.ffn(bloc.n2(x))
        derniers = x[torch.arange(B, device=self.appareil), n_val - 1]
        return self._choisir(self._logits(derniers)).tolist()


class Interacteur:
    """Le modèle chargé, avec la boucle d'inférence. Exemple : `Interacteur.charger().repondre(["Who is …?"], executeur)` →
    [Conversation(say="The director of … is …", requetes=[…])]."""

    def __init__(self, reseau, tok, appareil: str = "cuda") -> None:
        self.reseau = reseau.eval()
        self.tok = tok
        self.appareil = appareil
        self.id = {t: tok.token_to_id(t) for t in SPECIAUX}
        self.interdits = [self.id[t] for t in ("<pad>", "<r>", "</r>", "<user>", "</user>")]
        self.natures = False             # les `follow` affichent-ils la nature des valeurs (monde B) : lu dans le modèle sauvé
        self.plan2 = False               # les résultats portent-ils le chemin de calque, etc. (plan 2) : lu dans le modèle sauvé
        self.avec_graphe = True          # le décodage par graphe CUDA (`_capturer`) ; faux : les mêmes pas lancés un à un

    @classmethod
    def charger(cls, chemin: Path = CHEMIN_MODELE, chemin_tok: Path = CHEMIN_TOKENISEUR, appareil: str | None = None) -> "Interacteur":
        import torch
        appareil = appareil or ("cuda" if torch.cuda.is_available() else "cpu")
        sauve = torch.load(chemin, map_location=appareil, weights_only=False)
        reseau = construire_reseau(**sauve["config"]).to(appareil)
        reseau.load_state_dict(sauve["etat"])
        inter = cls(reseau, charger_tokeniseur(chemin_tok), appareil)
        # le monde des égalités appris (PLAN-AGENT §9.10) : vrai, le modèle a appris sur des `follow` qui affichent la nature des valeurs
        # (« #42499 Julian Richards (1) person ») ; l'exécuteur doit lui rendre la même forme
        inter.natures = bool(sauve.get("natures", False))
        # le plan 2 (PLAN-REFLEXION §13) : le modèle a appris sur des résultats qui portent le chemin de calque des nœuds, avec les requêtes
        # génériques et la conversation rangée dans takalaya ; l'exécuteur doit lui rendre la même forme (`configurer`)
        inter.plan2 = bool(sauve.get("plan2", False))
        return inter

    def configurer(self, executeur) -> None:
        """Règle l'exécuteur comme le modèle l'a vu à l'entraînement : nature des valeurs (monde B), chemins de calque et requêtes
        génériques (plan 2)."""
        executeur.natures = self.natures
        if hasattr(executeur, "chemins"):
            executeur.chemins = executeur.generiques = self.plan2

    # ── la boucle d'inférence (28 octobre 2026, PLAN-AGENT §9.9) ──
    # Les mêmes conversations que `repondre_par_segments`, caractère pour caractère, en 5 à 6 fois moins de temps :
    # - un cache des clés et valeurs alloué une fois (`places` × `LONGUEUR_MAX` + marge), au lieu d'un `torch.cat` à chaque pas ;
    # - des « places » : chaque place porte une conversation ; dès qu'une conversation finit, la suivante prend sa place (pas de lot qui
    #   attend sa conversation la plus longue) ;
    # - le préremplissage incrémental : après un `<r>`, le texte entier est re-tokenisé (comme avant : c'est la garantie que le flux se
    #   découpe comme à l'entraînement), mais seuls les jetons qui suivent le plus long préfixe commun avec ce que la place a déjà en cache
    #   repassent dans le réseau — d'ordinaire ` <r> … </r> ` ;
    # - les arrêts (`</q>`, `</say>`, 200 jetons) lus tous les `pas_par_lecture` pas, en une seule copie de la carte vers le processeur,
    #   au lieu d'une copie par conversation et par pas (les pas faits après un arrêt sont jetés) ;
    # - (en option, `groupes=2`) deux moteurs (`Moteur`) en alternance : la carte décode un demi-lot pendant que le processeur exécute
    #   les requêtes de l'autre — sans gain mesuré depuis que l'exécuteur est rapide.

    def repondre(self, questions: list[str], executeur, sessions: list | None = None, prefixes: list[str] | None = None,
                 requetes_max: int = 12, lot: int = 256, pas_par_lecture: int = 8, longueur_max: int = 200,
                 progres=None, groupes: int = 1) -> list[Conversation]:
        """La boucle d'inférence (voir le docstring du module) sur des questions ; `prefixes` : un contexte déjà écrit avant la question
        (le tour précédent d'un dialogue) ; `lot` : le nombre de places (de conversations sur la carte en même temps), réparties en
        `groupes` moteurs qui tournent en alternance (la carte décode l'un pendant que le processeur exécute les requêtes de l'autre ;
        mesuré le 28 octobre sur 4 096 questions : 2 groupes de 256 places 21,8 s, 1 groupe 21,6 s, 2 groupes de 128 places 19,0 s contre
        14,6 s sur 2 048 — l'exécuteur ne prend plus que 12 % du temps depuis le cache des lemmes : un seul groupe par défaut) ;
        `progres(n, total)` appelé à chaque conversation finie. Les mêmes sorties que `repondre_par_segments` (voir le commentaire au-dessus)."""
        import torch
        from intellect.requetes import Session
        convs = [Conversation((prefixes[k].rstrip() + " " if prefixes else "") + f"<user> {q} </user> ", (sessions[k] if sessions else None) or Session())
                 for k, q in enumerate(questions)]
        if not convs:
            return convs
        places = min(lot, len(convs))
        groupes = max(1, min(groupes, places))
        tailles = [places // groupes + (1 if g < places % groupes else 0) for g in range(groupes)]
        cle = (tuple(tailles), pas_par_lecture, self.avec_graphe)
        if getattr(self, "cle_moteurs", None) != cle:
            self.moteurs = None
            self.moteurs = [Moteur(self.reseau, self.interdits, self.appareil, t, pas_par_lecture, self.avec_graphe) for t in tailles]
            self.cle_moteurs = cle
        with torch.no_grad(), torch.autocast(device_type="cuda", dtype=torch.bfloat16, enabled=self.appareil == "cuda"):
            self._boucle(convs, executeur, LONGUEUR_MAX - longueur_max, longueur_max, requetes_max, pas_par_lecture, progres)
        return convs

    def _boucle(self, convs, executeur, fenetre_max, longueur_max, requetes_max, pas_par_lecture, progres) -> None:
        """Les moteurs à tour de rôle : lire les jetons du paquet que la carte vient de finir (une copie), traiter les arrêts (requêtes
        exécutées sur le processeur pendant que la carte calcule le paquet de l'autre moteur), préremplir, relancer un paquet."""
        import torch
        fins = {self.id["</q>"]: "</q>", self.id["</say>"]: "</say>"}
        attente = list(range(len(convs)))[::-1]          # les conversations pas encore placées (la prochaine à la fin)
        compteur = {"finies": 0}

        class Groupe:
            def __init__(g, m: Moteur) -> None:
                g.m = m
                g.conv_de: list[int | None] = [attente.pop() if attente else None for _ in range(m.places)]
                g.generes: list[list[int]] = [[] for _ in range(m.places)]
                g.position = [m.colonne_libre] * m.places     # où la place écrit son prochain jeton (côté processeur)
                g.a_remplir = [(p, k) for p, k in enumerate(g.conv_de) if k is not None]
                g.lance = False

        groupes = [Groupe(m) for m in self.moteurs]

        def fin_de_segment(g: Groupe, p: int, fin: str) -> bool:
            """Le segment de la place p est fini : le texte, la requête exécutée ou la phrase ; rend vrai si la conversation continue."""
            c = convs[g.conv_de[p]]
            gen = g.generes[p]
            g.m.en_cache[p] = g.m.en_cache[p] + gen[:-1]   # le dernier jeton généré n'a pas été lu par le réseau
            morceau_texte = self.tok.decode(gen, skip_special_tokens=False)
            c.texte = c.texte + morceau_texte.strip()
            if fin == "</q>":
                m = re.search(r"<q>(.*)</q>\s*$", morceau_texte, re.S)
                requete = (m.group(1) if m else morceau_texte.replace("</q>", "")).strip()
                r = executeur.executer(requete, c.session)
                if r.erreur:
                    c.mal_formees += 1
                c.requetes.append((requete, r.texte))
                c.resultats.append(r)
                c.texte += f" <r> {r.texte} </r> "
                if len(c.requetes) >= requetes_max:
                    c.fini = True
            else:
                m = re.search(r"<say>(.*?)(?:</say>|$)", morceau_texte, re.S)
                c.say = m.group(1).strip() if m else morceau_texte.strip()
                c.fini = True
            return not c.fini

        def liberer(g: Groupe, p: int, suivants: list) -> None:
            """La conversation de la place p est finie : la suivante en attente prend la place."""
            compteur["finies"] += 1
            if progres:
                progres(compteur["finies"], len(convs))
            g.conv_de[p] = attente.pop() if attente else None
            if g.conv_de[p] is not None:
                suivants.append((p, g.conv_de[p]))
            else:
                g.position[p] = g.m.colonne_libre

        def preremplir(g: Groupe) -> None:
            """Le préremplissage des places qui commencent un segment (nouvelle conversation, ou après un `<r>`)."""
            while g.a_remplir:
                encodes = self.tok.encode_batch([convs[k].texte for _, k in g.a_remplir])
                # un texte qui tient dans la fenêtre est lu tel quel (comme avant le plan 2) ; un plus long perd ses échanges les plus
                # anciens, pas sa question (`fenetre_du_texte`)
                fenetres = [e.ids if len(e.ids) <= fenetre_max else fenetre_du_texte(self.tok, convs[k].texte, fenetre_max)
                            for e, (_, k) in zip(encodes, g.a_remplir)]
                premiers = g.m._preremplir([p for p, _ in g.a_remplir], fenetres)
                suivants: list = []
                for (p, k), w, j in zip(g.a_remplir, fenetres, premiers):
                    g.generes[p] = [j]
                    g.position[p] = len(w)
                    if j in fins or longueur_max <= 1:
                        if fin_de_segment(g, p, fins.get(j, "longueur")):
                            suivants.append((p, k))
                        else:
                            liberer(g, p, suivants)
                g.a_remplir = suivants
                g.m.g_derniers.copy_(torch.tensor([g.generes[p][-1] if g.conv_de[p] is not None else PAD for p in range(g.m.places)]))

        def lancer(g: Groupe) -> None:
            """`pas_par_lecture` pas sans regarder les jetons (aucune copie vers le processeur ; rejeu asynchrone du graphe)."""
            actives = [p for p in range(g.m.places) if g.conv_de[p] is not None]
            if not actives:
                return
            g.m.g_pos.copy_(torch.tensor(g.position))
            g.m.g_actif.copy_(g.m.g_pos != g.m.colonne_libre)
            longueur = min(g.m.longueur_cache, max(g.position[p] for p in actives) + pas_par_lecture)
            if g.m.graphe is not None:
                g.m._rejouer(longueur)
            else:
                g.m._lecture(longueur)
            g.lance = True

        def traiter(g: Groupe) -> None:
            """Les arrêts du paquet que la carte a fini pour ce groupe."""
            lus = g.m.g_tampon.tolist()
            g.lance = False
            for p in range(g.m.places):
                if g.conv_de[p] is None:
                    continue
                gen = g.generes[p]
                fin = None
                for j in lus[p]:
                    gen.append(j)
                    if j in fins:
                        fin = fins[j]
                        break
                    if len(gen) >= longueur_max:
                        fin = "longueur"
                        break
                if fin is None:
                    g.position[p] += pas_par_lecture
                elif fin_de_segment(g, p, fin):
                    g.a_remplir.append((p, g.conv_de[p]))
                else:
                    liberer(g, p, g.a_remplir)

        for g in groupes:
            preremplir(g)
            lancer(g)
        while any(g.lance for g in groupes):
            for g in groupes:
                if g.lance:
                    traiter(g)
                preremplir(g)
                lancer(g)

    def _segment(self, textes: list[str], longueur_max: int = 200) -> list[tuple[list[int], str]]:
        """Génère, pour chaque texte, jusqu'à `</q>` ou `</say>` (ou `longueur_max` jetons) ; rend (jetons générés, fin) par texte."""
        import torch
        tok = self.tok
        encodes = [tok.encode(t).ids[-(LONGUEUR_MAX - longueur_max):] for t in textes]
        B = len(encodes)
        L = max(len(e) for e in encodes)
        ids = torch.full((B, L), PAD, dtype=torch.long)
        masque = torch.zeros((B, L), dtype=torch.bool)
        for b, e in enumerate(encodes):
            ids[b, L - len(e):] = torch.tensor(e)
            masque[b, L - len(e):] = True
        ids, masque = ids.to(self.appareil), masque.to(self.appareil)
        positions = (masque.long().cumsum(1) - 1).clamp(min=0)
        caches = [{} for _ in self.reseau.blocs]
        fins = {self.id["</q>"]: "</q>", self.id["</say>"]: "</say>"}
        generes: list[list[int]] = [[] for _ in range(B)]
        termine = [None] * B
        with torch.no_grad(), torch.autocast(device_type="cuda", dtype=torch.bfloat16, enabled=self.appareil == "cuda"):
            logits = self.reseau(ids, positions, masque, caches, dernier_seulement=True)[:, -1]
            pos = positions[:, -1]
            for _ in range(longueur_max):
                logits = logits.float()
                logits[:, self.interdits] = -1e9
                suivant = logits.argmax(-1)
                for b in range(B):
                    if termine[b] is None:
                        j = int(suivant[b])
                        generes[b].append(j)
                        if j in fins:
                            termine[b] = fins[j]
                if all(t is not None for t in termine):
                    break
                masque = torch.cat([masque, torch.ones((B, 1), dtype=torch.bool, device=self.appareil)], dim=1)
                pos = pos + 1
                logits = self.reseau(suivant[:, None], pos[:, None], masque, caches)[:, -1]
        return [(g, t or "longueur") for g, t in zip(generes, termine)]

    def repondre_par_segments(self, questions: list[str], executeur, sessions: list | None = None, prefixes: list[str] | None = None,
                              requetes_max: int = 12, lot: int = 128) -> list[Conversation]:
        """L'ANCIENNE boucle d'inférence (jusqu'au 28 octobre 2026), gardée comme témoin : la nouvelle (`repondre`) doit rendre les mêmes
        conversations, caractère pour caractère (`tests/test_interaction_modele.py`, et les 12 576 du dev, PLAN-AGENT §9.9). Par lots fixes
        de `lot` conversations ; à chaque segment, le texte entier est re-tokenisé et repassé dans le réseau (le préremplissage refait),
        le cache grossit par `torch.cat`, et chaque pas lit les jetons un par un sur la carte (`int(suivant[b])`)."""
        from intellect.requetes import Session
        # le texte finit toujours par une espace avant un segment à générer : dans le flux d'entraînement, le jeton d'espace entre
        # `</user>` (ou `</r>`) et `<q>` n'est pas compté par la perte ; c'est donc le contexte qui le donne, le réseau écrit à partir de `<q>`
        convs = [Conversation((prefixes[k].rstrip() + " " if prefixes else "") + f"<user> {q} </user> ", (sessions[k] if sessions else None) or Session())
                 for k, q in enumerate(questions)]
        for debut in range(0, len(convs), lot):
            morceau = convs[debut:debut + lot]
            for _ in range(requetes_max + 1):
                actifs = [c for c in morceau if not c.fini]
                if not actifs:
                    break
                for c, (generes, fin) in zip(actifs, self._segment([c.texte for c in actifs])):
                    morceau_texte = self.tok.decode(generes, skip_special_tokens=False)
                    c.texte = c.texte + morceau_texte.strip()
                    if fin == "</q>":
                        m = re.search(r"<q>(.*)</q>\s*$", morceau_texte, re.S)
                        requete = (m.group(1) if m else morceau_texte.replace("</q>", "")).strip()
                        r = executeur.executer(requete, c.session)
                        if r.erreur:
                            c.mal_formees += 1
                        c.requetes.append((requete, r.texte))
                        c.resultats.append(r)
                        c.texte += f" <r> {r.texte} </r> "
                        if len(c.requetes) >= requetes_max:
                            c.fini = True
                    else:
                        m = re.search(r"<say>(.*?)(?:</say>|$)", morceau_texte, re.S)
                        c.say = m.group(1).strip() if m else morceau_texte.strip()
                        c.fini = True
        return convs
