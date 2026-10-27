"""Le modèle de l'interface générative : tokeniseur, réseau encodeur-décodeur, recherche en faisceau (PLAN-INTELLECT §8.6).

À quoi ça sert : mettre en phrase une liste de faits (« <m> nom <f> Kátia Lund <r> date of birth <o> 1966-03-13 <f> Kátia Lund <r>
occupation <o> film director ») — « Kátia Lund (born March 13, 1966) is a film director. ». Le modèle ne sait rien : il est entraîné de
zéro, sur nos seules paires faits → phrase (`interface_jeu.py`, `interface_questions.py`), sans modèle de langue préentraîné (un tel modèle
apporterait ses propres connaissances, donc des inventions).

- **Le tokeniseur** : BPE au niveau de l'octet (bibliothèque `tokenizers`), 16 000 entrées, appris sur les entrées et les sorties du jeu
  d'entraînement ; les marques `<q> <a> <m> <f> <r> <o>` sont des jetons spéciaux. Au niveau de l'octet, tout nom s'écrit (« Żuławski »
  sans jeton inconnu), et un nom de l'entrée se découpe comme le même nom dans la sortie : le décodeur apprend à le recopier.
- **Le réseau** : un transformeur encodeur-décodeur classique (Vaswani et al., 2017), normalisation avant chaque bloc, d = 512, 8 têtes,
  6 + 6 couches, couche cachée 2 048, plongements partagés entre l'entrée, la sortie et la projection finale — 52 millions de paramètres.
  L'attention est `scaled_dot_product_attention` de PyTorch.
- **Le décodage** : recherche en faisceau (K hypothèses par entrée, cache des clés et valeurs du décodeur), qui rend les K phrases
  classées : la vérification (`interface_verifier.py`) les essaie dans l'ordre.
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np

RACINE_POC = Path(__file__).resolve().parents[1]
CHEMIN_MODELE = RACINE_POC / "data" / "modeles" / "interface_generative.pt"
CHEMIN_TOKENISEUR = RACINE_POC / "data" / "modeles" / "interface_generative.tokeniseur.json"

SPECIAUX = ["<pad>", "<s>", "</s>", "<unk>", "<q>", "<a>", "<m>", "<f>", "<r>", "<o>"]
PAD, DEBUT, FIN = 0, 1, 2
TAILLE_VOCABULAIRE = 16000
LONGUEUR_ENTREE = 384
LONGUEUR_SORTIE = 192


def apprendre_tokeniseur(textes, chemin: Path = CHEMIN_TOKENISEUR, taille: int = TAILLE_VOCABULAIRE):
    """Apprend le BPE au niveau de l'octet sur un itérable de textes et l'écrit en JSON. Exemple : les entrées et sorties du train."""
    from tokenizers import Tokenizer, decoders, models, pre_tokenizers, trainers
    tok = Tokenizer(models.BPE(unk_token="<unk>"))
    tok.pre_tokenizer = pre_tokenizers.ByteLevel(add_prefix_space=True)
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


def _torch():
    import torch
    return torch


def construire_reseau(vocabulaire: int = TAILLE_VOCABULAIRE, d: int = 512, couches_encodeur: int = 6, couches_decodeur: int = 6,
                      tetes: int = 8, cachee: int = 2048, abandon: float = 0.1):
    """Le réseau encodeur-décodeur (voir le docstring du module). Rend un `nn.Module` avec `encoder(src)`, `decoder(tgt, memoire, …)` et
    `forward(src, tgt_entree) → logits`."""
    torch = _torch()
    import torch.nn as nn
    import torch.nn.functional as F

    class Attention(nn.Module):
        def __init__(self, croisee: bool = False):
            super().__init__()
            self.q = nn.Linear(d, d)
            self.kv = nn.Linear(d, 2 * d)
            self.sortie = nn.Linear(d, d)
            self.croisee = croisee

        def forward(self, x, source, masque=None, causal=False, cache=None):
            B, T, _ = x.shape
            q = self.q(x).view(B, T, tetes, d // tetes).transpose(1, 2)
            if cache is not None and self.croisee and "k" in cache:
                k, v = cache["k"], cache["v"]
            else:
                k, v = self.kv(source).view(B, source.shape[1], 2, tetes, d // tetes).permute(2, 0, 3, 1, 4)
                if cache is not None:
                    if not self.croisee and "k" in cache:
                        k = torch.cat([cache["k"], k], dim=2)
                        v = torch.cat([cache["v"], v], dim=2)
                    cache["k"], cache["v"] = k, v
            y = F.scaled_dot_product_attention(q, k, v, attn_mask=masque, dropout_p=abandon if self.training else 0.0,
                                               is_causal=causal and masque is None and cache is None)
            return self.sortie(y.transpose(1, 2).reshape(B, T, d))

    class Bloc(nn.Module):
        def __init__(self, decodeur: bool):
            super().__init__()
            self.n1 = nn.LayerNorm(d)
            self.auto = Attention()
            self.decodeur = decodeur
            if decodeur:
                self.n2 = nn.LayerNorm(d)
                self.croisee = Attention(croisee=True)
            self.n3 = nn.LayerNorm(d)
            self.ffn = nn.Sequential(nn.Linear(d, cachee), nn.GELU(), nn.Linear(cachee, d))
            self.abandon = nn.Dropout(abandon)

        def forward(self, x, memoire=None, masque_auto=None, masque_croise=None, causal=False, cache=None):
            h = self.n1(x)
            x = x + self.abandon(self.auto(h, h, masque_auto, causal=causal, cache=None if cache is None else cache["auto"]))
            if self.decodeur:
                x = x + self.abandon(self.croisee(self.n2(x), memoire, masque_croise,
                                                  cache=None if cache is None else cache["croise"]))
            return x + self.abandon(self.ffn(self.n3(x)))

    class Interface(nn.Module):
        def __init__(self):
            super().__init__()
            self.config = {"vocabulaire": vocabulaire, "d": d, "couches_encodeur": couches_encodeur,
                           "couches_decodeur": couches_decodeur, "tetes": tetes, "cachee": cachee, "abandon": abandon}
            self.plongement = nn.Embedding(vocabulaire, d, padding_idx=PAD)
            self.pos_entree = nn.Embedding(LONGUEUR_ENTREE, d)
            self.pos_sortie = nn.Embedding(LONGUEUR_SORTIE, d)
            self.encodeur = nn.ModuleList([Bloc(False) for _ in range(couches_encodeur)])
            self.decodeur = nn.ModuleList([Bloc(True) for _ in range(couches_decodeur)])
            self.n_enc = nn.LayerNorm(d)
            self.n_dec = nn.LayerNorm(d)
            self.abandon = nn.Dropout(abandon)
            nn.init.normal_(self.plongement.weight, std=d ** -0.5)

        def encoder(self, src):
            """src [B, S] → mémoire [B, S, d] et le masque de l'attention croisée [B, 1, 1, S] (vrai = à lire)."""
            masque = (src != PAD)[:, None, None, :]
            x = self.plongement(src) * math.sqrt(d) + self.pos_entree(torch.arange(src.shape[1], device=src.device))[None]
            x = self.abandon(x)
            for bloc in self.encodeur:
                x = bloc(x, masque_auto=masque)
            return self.n_enc(x), masque

        def decoder(self, tgt, memoire, masque, debut: int = 0, caches=None):
            """tgt [B, T] (les jetons à partir de la position `debut`) → logits [B, T, V] ; avec `caches`, un pas incrémental."""
            positions = torch.arange(debut, debut + tgt.shape[1], device=tgt.device)
            x = self.plongement(tgt) * math.sqrt(d) + self.pos_sortie(positions)[None]
            x = self.abandon(x)
            for k, bloc in enumerate(self.decodeur):
                x = bloc(x, memoire, masque_croise=masque, causal=caches is None, cache=None if caches is None else caches[k])
            return self.n_dec(x) @ self.plongement.weight.T

        def forward(self, src, tgt_entree):
            memoire, masque = self.encoder(src)
            return self.decoder(tgt_entree, memoire, masque)

    return Interface()


def nombre_de_parametres(reseau) -> int:
    return sum(p.numel() for p in reseau.parameters())


def faisceau(reseau, src, largeur: int = 5, longueur_max: int = 160, alpha: float = 0.6, interdits: list[int] | None = None):
    """La recherche en faisceau sur un lot `src` [B, S] : rend, pour chaque entrée, les `largeur` meilleures suites de jetons (sans
    <s> ni </s>) avec leur score (log-probabilité divisée par ((5 + longueur) / 6) ** alpha, la pénalité de longueur de Wu et al., 2016),
    du meilleur au moins bon."""
    torch = _torch()
    B = src.shape[0]
    K = largeur
    with torch.no_grad():
        memoire, masque = reseau.encoder(src)
        memoire = memoire.repeat_interleave(K, 0)
        masque = masque.repeat_interleave(K, 0)
        caches = [{"auto": {}, "croise": {}} for _ in reseau.decodeur]
        jetons = torch.full((B * K, 1), DEBUT, dtype=torch.long, device=src.device)
        scores = torch.zeros(B, K, device=src.device)
        scores[:, 1:] = -1e9                       # au premier pas, une seule hypothèse par entrée
        finies: list[list[tuple[float, list[int]]]] = [[] for _ in range(B)]
        vivantes = np.ones(B, dtype=bool)
        for pas in range(longueur_max):
            logits = reseau.decoder(jetons[:, -1:], memoire, masque, debut=pas, caches=caches)[:, -1].float()
            logp = torch.log_softmax(logits, -1)
            if interdits:
                logp[:, interdits] = -1e9
            V = logp.shape[-1]
            total = (scores.view(B * K, 1) + logp).view(B, K * V)
            meilleurs, indices = total.topk(2 * K, dim=-1)
            origine = indices // V
            jeton = indices % V
            nouveaux_scores = np.full((B, K), -1e9, np.float64)
            choix_origine = np.zeros((B, K), np.int64)
            choix_jeton = np.full((B, K), PAD, np.int64)
            m_cpu, o_cpu, j_cpu = meilleurs.cpu().numpy(), origine.cpu().numpy(), jeton.cpu().numpy()
            jetons_cpu = None
            for b in range(B):
                if not vivantes[b]:
                    continue
                pris = 0
                for c in range(2 * K):
                    if m_cpu[b, c] < -1e8:
                        break
                    if j_cpu[b, c] == FIN:
                        if jetons_cpu is None:
                            jetons_cpu = jetons.cpu().numpy()
                        suite = jetons_cpu[b * K + o_cpu[b, c], 1:].tolist()
                        finies[b].append((float(m_cpu[b, c]) / ((5 + len(suite) + 1) / 6) ** alpha, suite))
                        continue
                    nouveaux_scores[b, pris] = m_cpu[b, c]
                    choix_origine[b, pris] = o_cpu[b, c]
                    choix_jeton[b, pris] = j_cpu[b, c]
                    pris += 1
                    if pris == K:
                        break
                # une entrée est finie quand elle a K phrases et qu'aucune hypothèse vivante ne peut plus les battre
                if len(finies[b]) >= K:
                    pire = sorted(finies[b], reverse=True)[K - 1][0]
                    espoir = float(nouveaux_scores[b].max()) / ((5 + pas + 2) / 6) ** alpha
                    if espoir < pire:
                        vivantes[b] = False
            nouveaux_scores = torch.from_numpy(nouveaux_scores).float().to(src.device)
            choix_origine = torch.from_numpy(choix_origine).to(src.device)
            choix_jeton = torch.from_numpy(choix_jeton).to(src.device)
            if not vivantes.any():
                break
            rangs = (torch.arange(B, device=src.device)[:, None] * K + choix_origine).view(-1)
            jetons = torch.cat([jetons[rangs], choix_jeton.view(-1, 1)], dim=1)
            for c in caches:
                for k in ("k", "v"):
                    c["auto"][k] = c["auto"][k][rangs]
            scores = nouveaux_scores
        for b in range(B):
            if len(finies[b]) < K:              # la longueur maximale atteinte : les hypothèses vivantes comptent aussi
                for k in range(K):
                    if scores[b, k] > -1e8:
                        suite = jetons[b * K + k, 1:].tolist()
                        finies[b].append((float(scores[b, k]) / ((5 + len(suite)) / 6) ** alpha, suite))
    return [sorted(f, reverse=True)[:K] for f in finies]


class InterfaceGenerative:
    """Le modèle entraîné et son tokeniseur, chargés depuis leurs fichiers ; `ecrire(entrees)` rend les phrases du faisceau.

    Exemple : `InterfaceGenerative.charger().ecrire(["<m> nom <f> Ruth <r> instance of <o> impact crater <f> Ruth <r> located on
    astronomical body <o> Venus"])` → [["Ruth is an impact crater on Venus.", …]]."""

    def __init__(self, reseau, tokeniseur, appareil: str, infos: dict | None = None) -> None:
        self.reseau = reseau
        self.tokeniseur = tokeniseur
        self.appareil = appareil
        self.infos = infos or {}

    @classmethod
    def charger(cls, chemin: Path | str = CHEMIN_MODELE, appareil: str | None = None) -> "InterfaceGenerative":
        import os
        torch = _torch()
        appareil = appareil or os.environ.get("CORTEX_INTERFACE_APPAREIL") or ("cuda" if torch.cuda.is_available() else "cpu")
        sauve = torch.load(Path(chemin), map_location="cpu", weights_only=False)
        reseau = construire_reseau(**sauve["config"])
        reseau.load_state_dict(sauve["etat"])
        reseau.to(appareil).eval()
        # le chemin enregistré est absolu : s'il n'existe plus (modèle entraîné dans un autre dossier), le tokeniseur posé à côté du modèle
        chemin_tok = Path(sauve.get("tokeniseur", CHEMIN_TOKENISEUR))
        if not chemin_tok.exists():
            chemin_tok = Path(chemin).with_name(chemin_tok.name)
        tok = charger_tokeniseur(chemin_tok)
        return cls(reseau, tok, appareil, sauve.get("infos"))

    def encoder_textes(self, textes: list[str]):
        torch = _torch()
        ids = [e.ids[:LONGUEUR_ENTREE] for e in self.tokeniseur.encode_batch(textes)]
        L = max(len(i) for i in ids)
        tableau = np.zeros((len(ids), L), np.int64)
        for k, i in enumerate(ids):
            tableau[k, :len(i)] = i
        return torch.from_numpy(tableau).to(self.appareil)

    def ecrire(self, entrees: list[str], largeur: int = 5, lot: int = 64) -> list[list[str]]:
        """Les `largeur` phrases du faisceau pour chaque entrée, de la meilleure à la moins bonne."""
        torch = _torch()
        sortie: list[list[str]] = []
        for k in range(0, len(entrees), lot):
            src = self.encoder_textes(entrees[k:k + lot])
            with torch.autocast(device_type="cuda", dtype=torch.bfloat16, enabled=self.appareil.startswith("cuda")):
                resultats = faisceau(self.reseau, src, largeur=largeur)
            for hypotheses in resultats:
                textes = [" ".join(self.tokeniseur.decode(suite).split()) for _, suite in hypotheses]
                vus, uniques = set(), []
                for t in textes:
                    if t not in vus:
                        vus.add(t)
                        uniques.append(t)
                sortie.append(uniques)
        return sortie
