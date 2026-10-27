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


def construire_reseau(vocabulaire: int = TAILLE_VOCABULAIRE, d: int = 512, couches: int = 8, tetes: int = 8, cachee: int = 2048,
                      abandon: float = 0.1):
    """Le transformeur décodeur (voir le docstring du module). `forward(ids, positions, masque_cles, caches=None)` → logits ; avec `caches`
    (une liste par couche de {k, v}), un pas incrémental."""
    import torch
    import torch.nn as nn
    import torch.nn.functional as F

    dt = d // tetes

    def rope(x, positions):
        """Les positions rotatives (Su et al., 2021) : x [B, H, T, dt], positions [B, T]."""
        moitie = dt // 2
        freq = 1.0 / (10000 ** (torch.arange(0, moitie, device=x.device, dtype=torch.float32) / moitie))
        angles = positions[:, None, :, None].float() * freq[None, None, None, :]
        cos, sin = angles.cos().to(x.dtype), angles.sin().to(x.dtype)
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

        def forward(self, x, positions, masque, cache=None):
            B, T, _ = x.shape
            q, k, v = self.qkv(self.n1(x)).view(B, T, 3, tetes, dt).permute(2, 0, 3, 1, 4)
            q, k = rope(q, positions), rope(k, positions)
            if cache is not None:
                if "k" in cache:
                    k = torch.cat([cache["k"], k], dim=2)
                    v = torch.cat([cache["v"], v], dim=2)
                cache["k"], cache["v"] = k, v
            y = F.scaled_dot_product_attention(q, k, v, attn_mask=masque, dropout_p=abandon if self.training else 0.0)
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

        def forward(self, ids, positions=None, masque_cles=None, caches=None, dernier_seulement: bool = False):
            """ids [B, T] ; positions [B, T] (défaut 0…T−1) ; masque_cles [B, Tk] vrai = jeton réel (défaut : pas de remplissage) ;
            sans cache : attention causale sur la suite ; avec cache : les T jetons voient le cache et sont causaux entre eux."""
            B, T = ids.shape
            if positions is None:
                positions = torch.arange(T, device=ids.device)[None].expand(B, T)
            passe = 0 if caches is None or "k" not in caches[0] else caches[0]["k"].shape[2]
            causal = torch.ones(T, passe + T, dtype=torch.bool, device=ids.device).tril(diagonal=passe)
            masque = causal[None, None]
            if masque_cles is not None:
                # un jeton de remplissage (à gauche, à l'inférence) ne voit que lui-même : sinon sa ligne d'attention est vide, sa sortie
                # vaut NaN, et ce NaN passe dans le cache des couches suivantes (0 × NaN = NaN)
                soi = torch.zeros(T, passe + T, dtype=torch.bool, device=ids.device)
                soi[torch.arange(T, device=ids.device), passe + torch.arange(T, device=ids.device)] = True
                masque = (masque & masque_cles[:, None, None, :]) | soi[None, None]
            x = self.abandon(self.plongement(ids))
            for k, bloc in enumerate(self.blocs):
                x = bloc(x, positions, masque, None if caches is None else caches[k])
            if dernier_seulement:          # à l'inférence, seul le dernier jeton prédit : [B, 1, V] au lieu de [B, T, V]
                x = x[:, -1:]
            return self.n_fin(x) @ self.plongement.weight.T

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


class Interacteur:
    """Le modèle chargé, avec la boucle d'inférence. Exemple : `Interacteur.charger().repondre(["Who is …?"], executeur)` →
    [Conversation(say="The director of … is …", requetes=[…])]."""

    def __init__(self, reseau, tok, appareil: str = "cuda") -> None:
        self.reseau = reseau.eval()
        self.tok = tok
        self.appareil = appareil
        self.id = {t: tok.token_to_id(t) for t in SPECIAUX}
        self.interdits = [self.id[t] for t in ("<pad>", "<r>", "</r>", "<user>", "</user>")]

    @classmethod
    def charger(cls, chemin: Path = CHEMIN_MODELE, chemin_tok: Path = CHEMIN_TOKENISEUR, appareil: str | None = None) -> "Interacteur":
        import torch
        appareil = appareil or ("cuda" if torch.cuda.is_available() else "cpu")
        sauve = torch.load(chemin, map_location=appareil, weights_only=False)
        reseau = construire_reseau(**sauve["config"]).to(appareil)
        reseau.load_state_dict(sauve["etat"])
        return cls(reseau, charger_tokeniseur(chemin_tok), appareil)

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

    def repondre(self, questions: list[str], executeur, sessions: list | None = None, prefixes: list[str] | None = None,
                 requetes_max: int = 12, lot: int = 128) -> list[Conversation]:
        """La boucle d'inférence (voir le docstring du module) sur des questions ; `prefixes` : un contexte déjà écrit avant la question
        (le tour précédent d'un dialogue)."""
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
