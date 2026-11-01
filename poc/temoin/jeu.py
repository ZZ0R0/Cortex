"""Le jeu d'entraînement du témoin : CommitPackFT train (et dev pour l'arrêt) en exemples « chemin + message + morceau → éditions ».

À quoi ça sert : le témoin apprend, sur des commits de GitHub qui ne sont pas ceux de Cortex, à écrire les éditions d'un morceau de fichier
(`editions.py`) à partir du message. Aucun texte de Cortex n'est lu ici (ni par le tokeniseur).

Un exemple, en jetons : `<chemin> setup.py <msg> Add fuel-download to installed scripts <code> …le morceau… <edit> <old> …ancien…
<new> …nouveau… </e> <fin>` ; la perte ne porte que sur ce qui suit `<edit>` (les éditions et `<fin>`). Un morceau sans édition s'écrit
`<edit> <fin>`.

Chaque fichier est découpé deux fois : en morceaux de `MORCEAU_MAX` jetons (la lecture du test) et en morceaux de `PETIT_MORCEAU` jetons
— ainsi le modèle voit aussi des morceaux qu'il ne faut pas toucher : un fichier de CommitPackFT tient presque toujours en un morceau (le
plus long fait 2 937 caractères avant), alors qu'un fichier de Cortex en fait une vingtaine.

Lancement : `cd poc && ../.venv/bin/python -m temoin.jeu` → `data/jeux/temoin/tokeniseur.json`, `train.npz`, `dev.npz`, `jeu.resume.json`.
"""

from __future__ import annotations

import argparse
import json
import multiprocessing
import time
from collections import Counter
from pathlib import Path

import numpy as np

from temoin.editions import CHEMIN_MAX, FENETRE, MESSAGE_MAX, MORCEAU_MAX, decouper, editions_de_reference, lignes
from temoin.partage import CHEMIN_PARTAGE_COMMITPACKFT, JEUX_CODE, JEUX_TEMOIN

SPECIAUX = ["<pad>", "<chemin>", "<msg>", "<code>", "<edit>", "<old>", "<new>", "</e>", "<fin>"]
PAD = 0
TAILLE_VOCABULAIRE = 4096
PETIT_MORCEAU = 160
CHEMIN_TOKENISEUR = JEUX_TEMOIN / "tokeniseur.json"


def apprendre_tokeniseur(textes, chemin: Path = CHEMIN_TOKENISEUR, taille: int = TAILLE_VOCABULAIRE):
    """Le BPE au niveau de l'octet du modèle d'interaction (`intellect/interaction_modele.apprendre_tokeniseur` : chiffres un par un,
    `ByteLevel` sans espace préfixe), avec les balises du témoin ; 4 096 jetons."""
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


def ids_speciaux(tok) -> dict[str, int]:
    return {s: tok.token_to_id(s) for s in SPECIAUX}


def encoder(tok, texte: str) -> list[int]:
    return tok.encode(texte).ids if texte else []


def morceaux_du_fichier(tok, avant: str, budget: int = MORCEAU_MAX) -> tuple[list[tuple[int, int]], list[list[int]]]:
    """Les morceaux du texte d'avant (plages de lignes) et les jetons de chacun (coupés à `MORCEAU_MAX`).

    Ce qu'elle fait : compte les jetons ligne par ligne (`encode_batch`), découpe (`editions.decouper`), puis encode chaque morceau d'un
    bloc (le compte par ligne n'est qu'une estimation : une ligne encodée seule ou dans son morceau peut différer d'un jeton)."""
    ls = lignes(avant)
    comptes = [len(e.ids) for e in tok.encode_batch(ls)] if ls else []
    morceaux = decouper(comptes, budget)
    textes = ["".join(ls[a:b]) for a, b in morceaux]
    return morceaux, [e.ids[:MORCEAU_MAX] if t else [] for e, t in zip(tok.encode_batch(textes), textes)]


def entree(tok, chemin: str, message: str, ids_morceau: list[int]) -> list[int]:
    """Les jetons que le modèle lit pour un morceau : `<chemin> … <msg> … <code> … <edit>`."""
    s = ids_speciaux(tok)
    return ([s["<chemin>"]] + encoder(tok, chemin)[:CHEMIN_MAX] + [s["<msg>"]] + encoder(tok, message)[:MESSAGE_MAX]
            + [s["<code>"]] + ids_morceau + [s["<edit>"]])


def sortie(tok, editions: list[tuple[str, str]]) -> list[int]:
    """Les jetons que le modèle écrit pour un morceau : `<old> … <new> … </e>` par édition, puis `<fin>`."""
    s = ids_speciaux(tok)
    ids = []
    for ancien, nouveau in editions:
        ids += [s["<old>"]] + encoder(tok, ancien) + [s["<new>"]] + encoder(tok, nouveau) + [s["</e>"]]
    return ids + [s["<fin>"]]


def lire_sortie(tok, ids: list[int]) -> tuple[list[tuple[str, str]], bool]:
    """Les éditions écrites par le modèle (l'inverse de `sortie`) ; le booléen dit si la sortie est bien formée (chaque `<old>` suivi
    d'un `<new>` puis d'un `</e>`, et `<fin>` à la fin). Une édition mal formée est écartée."""
    s = ids_speciaux(tok)
    editions, bien_formee, i = [], True, 0
    fin = ids.index(s["<fin>"]) if s["<fin>"] in ids else len(ids)
    if fin == len(ids):
        bien_formee = False
    ids = ids[:fin]
    while i < len(ids):
        if ids[i] != s["<old>"]:
            bien_formee = False
            i += 1
            continue
        try:
            j = ids.index(s["<new>"], i + 1)
            k = ids.index(s["</e>"], j + 1)
        except ValueError:
            bien_formee = False
            break
        partie_a, partie_b = ids[i + 1:j], ids[j + 1:k]
        if any(x in s.values() for x in partie_a + partie_b):
            bien_formee = False
        else:
            editions.append((tok.decode(partie_a, skip_special_tokens=False), tok.decode(partie_b, skip_special_tokens=False)))
        i = k + 1
    return editions, bien_formee


# ═══════════════════════════════ les exemples ═══════════════════════════════

_TOK = None


def _exemples_d_un_fichier(paquet: dict) -> dict:
    """Un fichier de CommitPackFT → ses exemples (deux découpes), et pourquoi des morceaux sont écartés."""
    global _TOK
    if _TOK is None:
        _TOK = charger_tokeniseur()
    tok = _TOK
    bilan, exemples, vus = Counter(), [], set()
    for budget in (MORCEAU_MAX, PETIT_MORCEAU):
        morceaux, ids_morceaux = morceaux_du_fichier(tok, paquet["avant"], budget)
        ref = editions_de_reference(paquet["avant"], paquet["apres"], morceaux)
        if not ref.exacte:
            bilan["fichiers à référence inexacte"] += 1
            continue
        for ids_m, editions in zip(ids_morceaux, ref.par_morceau):
            e, s = entree(tok, paquet["chemin"], paquet["message"], ids_m), sortie(tok, editions)
            if len(e) + len(s) > FENETRE:
                bilan["morceaux à sortie trop longue"] += 1
                continue
            cle = tuple(e + s)
            if cle in vus:
                continue
            vus.add(cle)
            exemples.append((e, s))
            bilan["exemples"] += 1
            bilan["exemples sans édition"] += not editions
    return {"exemples": exemples, "bilan": bilan}


def paquets_commitpackft(numeros: set[int]) -> list[dict]:
    """Les fichiers de CommitPackFT dont le numéro (ligne de `data.jsonl`) est demandé : chemin, message (le sujet), avant, après."""
    paquets = []
    with (JEUX_CODE / "commitpackft" / "data.jsonl").open(encoding="utf-8") as f:
        for numero, ligne in enumerate(f):
            if numero in numeros:
                d = json.loads(ligne)
                paquets.append({"numero": numero, "depot": d["repos"].split(",")[0], "chemin": d["new_file"].replace("\\", "/"),
                                "message": d["subject"][:200], "avant": d["old_contents"], "apres": d["new_contents"]})
    return paquets


def ecrire(exemples: list[tuple[list[int], list[int]]], chemin: Path) -> None:
    """Les exemples en un tableau plat de jetons (uint16), les débuts, et l'indice où commence la sortie de chacun."""
    longueurs = np.array([len(e) + len(s) for e, s in exemples], dtype=np.int64)
    debuts = np.concatenate([[0], np.cumsum(longueurs)[:-1]])
    plat = np.fromiter((x for e, s in exemples for x in e + s), dtype=np.uint16, count=int(longueurs.sum()))
    np.savez(chemin, jetons=plat, debuts=debuts, longueurs=longueurs, sorties=np.array([len(e) for e, _ in exemples], dtype=np.int64))


def main() -> None:
    parser = argparse.ArgumentParser(description="le jeu d'entraînement du témoin")
    parser.add_argument("--processus", type=int, default=16)
    arguments = parser.parse_args()
    debut = time.time()
    partage = json.loads(CHEMIN_PARTAGE_COMMITPACKFT.read_text())
    train = paquets_commitpackft(set(partage["train"]))
    if not CHEMIN_TOKENISEUR.exists():
        apprendre_tokeniseur((t for p in train for t in (p["message"], p["chemin"], p["avant"], p["apres"])))
    resume = {"tokeniseur": str(CHEMIN_TOKENISEUR.relative_to(JEUX_TEMOIN.parents[2])), "vocabulaire": TAILLE_VOCABULAIRE,
              "fenêtre": {"chemin": CHEMIN_MAX, "message": MESSAGE_MAX, "morceau": MORCEAU_MAX, "petit morceau": PETIT_MORCEAU,
                          "fenêtre totale": FENETRE}}
    for nom, paquets in (("train", train), ("dev", paquets_commitpackft(set(partage["dev"])))):
        with multiprocessing.get_context("fork").Pool(arguments.processus) as pool:
            resultats = pool.map(_exemples_d_un_fichier, paquets, chunksize=64)
        exemples = [x for r in resultats for x in r["exemples"]]
        bilan = Counter()
        for r in resultats:
            bilan.update(r["bilan"])
        ecrire(exemples, JEUX_TEMOIN / f"{nom}.npz")
        longueurs = [len(e) + len(s) for e, s in exemples]
        resume[nom] = {"fichiers": len(paquets), **dict(bilan), "jetons": int(sum(longueurs)),
                       "jetons de sortie": int(sum(len(s) for _, s in exemples)), "longueur max": max(longueurs)}
    resume["secondes"] = round(time.time() - debut, 1)
    (JEUX_TEMOIN / "jeu.resume.json").write_text(json.dumps(resume, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(resume, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
