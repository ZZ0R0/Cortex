"""C4 pas 2 : le marcheur sur le code — un réseau qui, à chaque trou, désigne une option de la liste du tuteur ; il n'écrit rien.

À quoi ça sert : le marcheur de 2Wiki choisit à chaque pas une relation puis une cible parmi les sorties que takalaya offre ; le marcheur du
code choisit à chaque trou du programme partiel (instruction, gabarit d'expression, nom, attribut, littéral, mot-clé…) une option de la
liste que l'environnement (`demonstrations.Environnement`, les listes des tuteurs de C2 / C3) offre, jusqu'à ce qu'il n'y ait plus de trou.

Ce que le réseau lit, sur un cas réel (MBPP 17, `square_perimeter`, au trou du nom gauche de `⟨nom⟩ * ⟨int⟩`) :
- le **contexte** : la sorte du trou (`nom`), sa place (`BinOp.left`), l'énoncé (« Write a function to find the perimeter of a square. »),
  la signature et les tests visibles (`assert square_perimeter(10)==40`…), le programme partiel où le trou courant est marqué
  (`return ⟨?⟩ * ⟨_⟩`) ;
- chaque **option** : son texte (`a`, `len`, `range`…) et des traits — le log-score du tuteur (ce que le réseau ne voit pas autrement :
  les comptes du corpus et de MBPP train), son rang dans la liste, s'il est déjà écrit dans le programme, dans l'énoncé ou les tests,
  s'il est un paramètre, une variable neuve.
Le score d'une option = un MLP sur (vecteur de l'option, ce que l'option lit dans le contexte par attention, vecteur du contexte) + le
log-score du tuteur multiplié par un poids appris (produit d'experts : le réseau apprend la correction du tuteur, PLAN-TUTEUR §5.3).

Taille : d = 160, 4 couches d'encodeur, vocabulaire haché de 8 192 jetons → 3,2 M de paramètres (borne : 5 M).
"""

from __future__ import annotations

import functools
import math
import re
import zlib

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

VOCABULAIRE = 8192
SPECIAUX = ["<pad>", "<cls>", "<sep>", "⟨?⟩", "⟨_⟩", "⟨…⟩", "⏎", "⇥", "⟨fin⟩", "<opt>"]
PAD, CLS, SEP = 0, 1, 2
JETON = re.compile(r"⟨\?⟩|⟨_⟩|⟨…⟩|⟨fin⟩|[A-Za-z]+|\d+|[^\sA-Za-z\d]")
LONGUEURS = {"site": 8, "enonce": 64, "tests": 128, "programme": 224}
JETONS_OPTION = 24
TRAITS = 9
SORTES = ["instr", "expr", "nom", "nom_local", "cible", "attr", "lit", "kw", "op", "module", "module_from", "nom_importe"]
FRAIS = re.compile(r"^[va]\d+$")


def id_du_jeton(j: str) -> int:
    if j in _SPECIAUX:
        return _SPECIAUX[j]
    return len(SPECIAUX) + zlib.crc32(j.encode("utf-8")) % (VOCABULAIRE - len(SPECIAUX))


_SPECIAUX = {s: i for i, s in enumerate(SPECIAUX)}


def jetons(texte: str) -> list[int]:
    """`max_of_nth(test_list, N)` → max, _, of, _, nth, (, test, _, list, ,, N, ) en ids hachés."""
    return [id_du_jeton(j) for j in JETON.findall(texte)]


def jetons_de_code(texte: str) -> list[int]:
    """Le code ligne par ligne : `⏎`, un `⇥` par niveau d'indentation (4 espaces), puis les jetons de la ligne."""
    sortie = []
    for l in texte.split("\n"):
        if not l.strip():
            continue
        sortie.append(_SPECIAUX["⏎"])
        sortie += [_SPECIAUX["⇥"]] * ((len(l) - len(l.lstrip(" "))) // 4)
        sortie += jetons(l.strip())
    return sortie


def fenetre(ids: list[int], n: int, centre_sur: int = _SPECIAUX["⟨?⟩"]) -> list[int]:
    """Au plus n jetons, centrés sur le trou courant quand le programme est trop long."""
    if len(ids) <= n:
        return ids
    try:
        k = ids.index(centre_sur)
    except ValueError:
        return ids[-n:]
    debut = max(0, min(k - n // 2, len(ids) - n))
    return ids[debut:debut + n]


class Specification:
    """Les jetons fixes d'une tâche (énoncé, signature + tests) et les ensembles qui servent aux traits des options."""

    def __init__(self, tache: dict):
        self.enonce = jetons(tache.get("enonce", ""))[: LONGUEURS["enonce"]]
        sig = f"def {tache['entree']}({', '.join(tache['parametres'])}):"
        self.tests = (jetons(sig) + [SEP] + [x for t in tache["tests"] for x in jetons(t) + [SEP]])[: LONGUEURS["tests"]]
        self.parametres = {p.lstrip("*") for p in tache["parametres"]}
        texte = tache.get("enonce", "") + " " + " ".join(tache["tests"])
        self.mots = set(re.findall(r"[A-Za-z_][A-Za-z_0-9]*|\d+(?:\.\d+)?", texte))
        self.texte = texte
        # les paramètres anonymisés (C4 suite) : le k-ième paramètre s'écrit p1, p2… dans la signature, le programme et les options
        self.anonymes = {p.lstrip("*"): f"p{i + 1}" for i, p in enumerate(tache["parametres"])}
        sig_a = f"def {tache['entree']}({', '.join(self.anonymiser(p) for p in tache['parametres'])}):"
        self.tests_anonymes = (jetons(sig_a) + [SEP] + [x for t in tache["tests"] for x in jetons(t) + [SEP]])[: LONGUEURS["tests"]]

    def anonymiser(self, texte: str) -> str:
        """`def sort_matrix(M):` / `sorted(⟨?⟩, …)` → les noms des paramètres remplacés par p1, p2… (mot entier)."""
        if not self.anonymes:
            return texte
        if not hasattr(self, "_motif"):
            self._motif = re.compile(r"\b(" + "|".join(re.escape(p) for p in sorted(self.anonymes, key=len, reverse=True)) + r")\b")
        return self._motif.sub(lambda m: self.anonymes[m.group(1)], texte)


def contexte(spec: Specification, sorte: str, site: str, texte: str, anonyme: bool = False) -> list[int]:
    site_ids = [id_du_jeton("§" + sorte)] + jetons(site)[: LONGUEURS["site"]]
    prog = fenetre(jetons_de_code(spec.anonymiser(texte) if anonyme else texte), LONGUEURS["programme"])
    return [CLS] + site_ids + [SEP] + spec.enonce + [SEP] + (spec.tests_anonymes if anonyme else spec.tests) + [SEP] + prog


def traits_des_options(spec: Specification, texte: str, options: list, deja_ecrit: str = "tout") -> np.ndarray:
    """Pour chaque option [valeur, log-score du tuteur] : log-score, écart au premier, log du rang, premier ou non, déjà écrite dans
    le programme, dans l'énoncé ou les tests, paramètre, variable neuve, `⟨fin⟩`.

    `deja_ecrit` : « tout » (C4) — le trait 4 vaut 1 pour tout mot déjà écrit dans le programme, natif ou fonction compris (`sorted`
    dans `sorted(⟨?⟩, key=⟨_⟩)`) ; « locaux » (C4 suite, levier 3) — seulement pour une variable locale déjà liée (v1, v2…, a1 : les
    noms neufs de l'environnement). Cas réel MBPP 12 : avec « tout », `sorted` reçoit le trait à l'argument de `sorted` et le réseau
    le préfère au paramètre `M` ; avec « locaux », non."""
    mots_prog = set(re.findall(r"[A-Za-z_][A-Za-z_0-9]*|\d+(?:\.\d+)?", texte))
    lp0 = options[0][1] if options else 0.0
    sortie = []
    for r, (v, lp) in enumerate(options):
        v = str(v)
        nu = v.strip("'\"")
        sortie.append([lp / 5.0, (lp - lp0) / 5.0, math.log1p(r) / 3.0, 1.0 if r == 0 else 0.0,
                       1.0 if (v in mots_prog and (deja_ecrit == "tout" or FRAIS.match(v))) else 0.0,
                       1.0 if (v in spec.mots or (nu and nu in spec.texte and len(nu) > 1)) else 0.0,
                       1.0 if v in spec.parametres else 0.0, 1.0 if FRAIS.match(v) else 0.0, 1.0 if v == "⟨fin⟩" else 0.0])
    return np.asarray(sortie, dtype=np.float32).reshape(len(options), TRAITS)


@functools.lru_cache(maxsize=200_000)
def _jetons_d_option(v: str) -> tuple:
    return tuple((jetons(v) or [_SPECIAUX["<opt>"]])[:JETONS_OPTION])


def jetons_d_option(v) -> tuple:
    """Les jetons d'une option (un n-uplet partagé entre les pas : les mêmes gabarits reviennent à chaque pas)."""
    return _jetons_d_option(str(v))


def encoder_pas(spec: Specification, sorte: str, site: str, texte: str, options: list, deja_ecrit: str = "tout",
                anonyme: bool = False) -> dict:
    """Un pas en entrées du réseau : contexte (ids), options (ids par option), traits, sorte.

    `anonyme` (C4 suite) : les paramètres s'écrivent p1, p2… dans le contexte et dans le texte des options (les traits, eux, sont
    calculés sur les vrais noms). Cas réel MBPP 12 : le réseau range le paramètre `M` 28ᵉ à l'argument de `sorted(⟨?⟩, …)` ; le même
    pas avec le paramètre renommé `m`, `lst` ou `arr` le met 1ᵉʳ — c'est le jeton « M », rare, qui le relègue."""
    opts = [jetons_d_option(spec.anonymes.get(str(v), v) if anonyme else v) for v, _ in options]
    return {"ctx": contexte(spec, sorte, site, texte, anonyme), "opt": opts,
            "traits": traits_des_options(spec, texte, options, deja_ecrit), "sorte": SORTES.index(sorte) if sorte in SORTES else 0}


def assembler(pas: list[dict], appareil) -> dict:
    """Un lot de pas → tenseurs remplis : ctx [B, L], opt [B, O, J], traits [B, O, TRAITS], masque des options [B, O]."""
    B = len(pas)
    L = max(len(p["ctx"]) for p in pas)
    O = max(len(p["opt"]) for p in pas)
    J = max(len(o) for p in pas for o in p["opt"])
    ctx = np.zeros((B, L), dtype=np.int64)
    opt = np.zeros((B, O, J), dtype=np.int64)
    traits = np.zeros((B, O, TRAITS), dtype=np.float32)
    masque = np.zeros((B, O), dtype=bool)
    for b, p in enumerate(pas):
        ctx[b, : len(p["ctx"])] = p["ctx"]
        for i, o in enumerate(p["opt"]):
            opt[b, i, : len(o)] = o
        traits[b, : len(p["traits"])] = p["traits"]
        masque[b, : len(p["opt"])] = True
    ctx, opt, traits, masque = (torch.from_numpy(x) for x in (ctx, opt, traits, masque))
    sorte = torch.tensor([p["sorte"] for p in pas], dtype=torch.long)
    return {"ctx": ctx.to(appareil), "opt": opt.to(appareil), "traits": traits.to(appareil), "masque": masque.to(appareil),
            "sorte": sorte.to(appareil)}


class Marcheur(nn.Module):
    """Le réseau : un encodeur du contexte (transformeur), un encodeur d'option (jetons + positions, moyenne et maximum), une attention
    de l'option vers le contexte, un MLP de score, et le log-score du tuteur ajouté avec un poids appris par sorte de trou."""

    def __init__(self, d: int = 160, couches: int = 4, tetes: int = 4, longueur_max: int = 512, avec_tuteur: bool = True,
                 deja_ecrit: str = "tout", anonyme: bool = False):
        """`avec_tuteur` False : l'ablation — le réseau ne reçoit ni le log-score du tuteur ni le rang de l'option dans sa liste (traits
        0 à 3 mis à zéro, pas de terme a priori) ; il ne voit que le texte des options, le contexte et les autres traits."""
        super().__init__()
        self.avec_tuteur = avec_tuteur
        self.config = {"d": d, "couches": couches, "tetes": tetes, "longueur_max": longueur_max, "avec_tuteur": avec_tuteur,
                       "deja_ecrit": deja_ecrit, "anonyme": anonyme}
        self.plongement = nn.Embedding(VOCABULAIRE, d, padding_idx=PAD)
        self.position = nn.Embedding(longueur_max, d)
        self.position_option = nn.Embedding(JETONS_OPTION, d)
        self.sorte = nn.Embedding(len(SORTES), d)
        couche = nn.TransformerEncoderLayer(d, tetes, 4 * d, dropout=0.1, batch_first=True, norm_first=True, activation="gelu")
        self.encodeur = nn.TransformerEncoder(couche, couches, enable_nested_tensor=False)
        self.n_ctx = nn.LayerNorm(d)
        self.requete = nn.Linear(2 * d, d)          # la requête : le jeton <cls> et le jeton du trou courant ⟨?⟩
        self.option = nn.Sequential(nn.Linear(2 * d + TRAITS, d), nn.GELU(), nn.Linear(d, d))
        self.attention = nn.MultiheadAttention(d, tetes, dropout=0.0, batch_first=True)
        self.score = nn.Sequential(nn.Linear(3 * d + TRAITS, d), nn.GELU(), nn.Linear(d, 1))
        self.poids_tuteur = nn.Embedding(len(SORTES), 1)
        nn.init.constant_(self.poids_tuteur.weight, 1.0)
        nn.init.normal_(self.plongement.weight, std=0.02)

    def forward(self, lot: dict) -> torch.Tensor:
        """Logits [B, O] (−inf hors des options)."""
        ctx, opt, traits, masque, sorte = lot["ctx"], lot["opt"], lot["traits"], lot["masque"], lot["sorte"]
        if not self.avec_tuteur:
            traits = torch.cat([torch.zeros_like(traits[..., :4]), traits[..., 4:]], -1)
        B, L = ctx.shape
        pos = torch.arange(L, device=ctx.device)[None]
        x = self.plongement(ctx) + self.position(pos)
        x[:, 0] = x[:, 0] + self.sorte(sorte)
        pad = ctx == PAD
        h = self.n_ctx(self.encodeur(x, src_key_padding_mask=pad))
        trou = (ctx == _SPECIAUX["⟨?⟩"]).float()
        trou = trou / trou.sum(1, keepdim=True).clamp(min=1)
        q = self.requete(torch.cat([h[:, 0], torch.einsum("bl,bld->bd", trou, h)], -1))      # [B, d]
        _, O, J = opt.shape
        e = self.plongement(opt) + self.position_option(torch.arange(J, device=opt.device))[None, None]
        present = (opt != PAD).unsqueeze(-1)
        moyenne = (e * present).sum(2) / present.sum(2).clamp(min=1)
        maximum = e.masked_fill(~present, -1e4).max(2).values
        o = self.option(torch.cat([moyenne, maximum, traits], -1))          # [B, O, d]
        lu, _ = self.attention(o + q[:, None], h, h, key_padding_mask=pad)   # [B, O, d] : ce que l'option lit dans le contexte
        s = self.score(torch.cat([o, lu, o * q[:, None], traits], -1)).squeeze(-1)
        if self.avec_tuteur:
            s = s + self.poids_tuteur(sorte) * traits[..., 0] * 5.0          # le log-score du tuteur (trait 0 = log-score / 5)
        return s.masked_fill(~masque, float("-inf"))


def nombre_de_parametres(m: nn.Module) -> int:
    return sum(p.numel() for p in m.parameters())


# ═══════════════════════════════ la politique sur l'environnement ═══════════════════════════════

class Politique:
    """Le réseau branché sur l'environnement : `log_probs(spec, états)` → pour chaque état, les log-probabilités de ses options."""

    def __init__(self, reseau: Marcheur | None, appareil, temperature: float = 1.0):
        self.reseau = reseau
        self.appareil = appareil
        self.temperature = temperature

    def pas_de(self, env, spec: Specification, e) -> dict:
        t = e.pile[0]
        options = [[v, lp] for v, lp, _ in e.options]
        cfg = self.reseau.config if self.reseau is not None else {}
        return encoder_pas(spec, t.sorte, t.place if t.sorte == "instr" else t.site, env.rendre_partiel(e, marques=True), options,
                           cfg.get("deja_ecrit", "tout"), cfg.get("anonyme", False))

    @torch.no_grad()
    def log_probs(self, env, spec: Specification, etats: list) -> list:
        if self.reseau is None:                   # le tuteur seul : ses log-scores renormalisés
            sortie = []
            for e in etats:
                lp = torch.tensor([x[1] for x in e.options])
                sortie.append(torch.log_softmax(lp, 0).tolist())
            return sortie
        pas = [self.pas_de(env, spec, e) for e in etats]
        sortie = []
        for k in range(0, len(pas), 64):
            lot = assembler(pas[k:k + 64], self.appareil)
            logits = self.reseau(lot) / self.temperature
            lp = torch.log_softmax(logits, -1).cpu()
            for b in range(lp.shape[0]):
                sortie.append(lp[b, : len(pas[k + b]["opt"])].tolist())
        return sortie


def cle_partielle(env, n) -> tuple:
    """La clé de dédoublonnage d'un programme partiel : son texte et, pour chaque trou restant, sa sorte, sa place et les racines
    permises. Deux programmes partiels de même texte mais de trous différents (`return ⟨?⟩` qui attend un appel, `return ⟨?⟩` qui
    attend une opération binaire) ne sont pas le même."""
    return (env.rendre_partiel(n), tuple((t.sorte, t.site, t.place, t.racines, t.f1, t.f2, t.profondeur) for t in n.pile))


dedoublonner_par_trous = True       # False : le dédoublonnage de C4 (texte seul), pour reproduire ses chiffres


def faisceau(env, tache: dict, politique: Politique, largeur: int, pas_max: int = 160, finis_max: int | None = None) -> list:
    """La recherche en faisceau : à chaque pas, chaque état du faisceau est prolongé par ses `largeur` meilleures options, et les
    `largeur` meilleurs prolongements (somme des log-probabilités) sont gardés. Un état sans trou est un programme complet : il sort
    du faisceau. Rend [(log-probabilité, programme, choix)] par score décroissant, programmes distincts. `largeur` = 1 : glouton."""
    spec = Specification(tache)
    e0 = env.commencer(tache)
    faisceau_ = [(0.0, e0, ())]
    finis, vus = [], set()
    finis_max = finis_max or 4 * largeur
    for _ in range(pas_max):
        if not faisceau_ or len(finis) >= finis_max:
            break
        lps = politique.log_probs(env, spec, [e for _, e, _ in faisceau_])
        candidats = []
        for (s, e, ch), lp in zip(faisceau_, lps):
            ordre = sorted(range(len(lp)), key=lambda i: -lp[i])[:largeur]
            for i in ordre:
                candidats.append((s + lp[i], e, i, ch))
        candidats.sort(key=lambda x: -x[0])
        nouveau, partiels = [], set()
        for s, e, i, ch in candidats:
            if len(nouveau) >= largeur:
                break
            n = env.suivant(e, i)
            if n is None:
                continue
            if n.pile:
                # deux chemins mènent souvent au même programme partiel (gabarit entier ou étage puis feuilles) : un seul est gardé,
                # le plus probable, sinon le faisceau se remplit de copies du même programme. C4 dédoublonnait sur le texte seul ;
                # C4 suite (`cle_partielle`) : le texte ET les trous restants — `return ⟨?⟩` après `renvoi{valeur:appel}` et après
                # `renvoi{valeur:opération_binaire}` ont le même texte, et le second était jeté
                cle = cle_partielle(env, n) if dedoublonner_par_trous else env.rendre_partiel(n)
                if cle in partiels:
                    continue
                partiels.add(cle)
            ch2 = ch + ((e.pile[0].sorte, e.options[i][0], i + 1, len(e.options)),)
            if not n.pile:
                prog = env.programme(n)
                if prog is not None and prog not in vus:
                    vus.add(prog)
                    finis.append((s, prog, ch2))
                continue
            if not n.options:
                continue
            nouveau.append((s, n, ch2))
        faisceau_ = nouveau
    finis.sort(key=lambda x: -x[0])
    return finis


def echantillonner(env, tache: dict, politique: Politique, generateur: torch.Generator, pas_max: int = 160):
    """Une trajectoire tirée selon la politique (pour le renforcement) : (programme ou None, [(pas encodé, indice choisi)])."""
    spec = Specification(tache)
    e = env.commencer(tache)
    trajet = []
    for _ in range(pas_max):
        if not e.pile:
            return env.programme(e), trajet
        if not e.options:
            return None, trajet
        pas = politique.pas_de(env, spec, e)
        lot = assembler([pas], politique.appareil)
        with torch.no_grad():
            p = torch.softmax(politique.reseau(lot)[0] / politique.temperature, -1).cpu()
        i = int(torch.multinomial(p, 1, generator=generateur))
        trajet.append((pas, i))
        n = env.suivant(e, i)
        if n is None:
            return None, trajet
        e = n
    return None, trajet
