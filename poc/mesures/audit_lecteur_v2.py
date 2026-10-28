#!/usr/bin/env python3
"""La lecture à la main de ce que le lecteur V2 écrit hors de 2Wiki (PLAN §8.16) : la pollution de la base et la précision de ses faits.

    .venv/bin/python poc/mesures/audit_lecteur_v2.py evenements --base poc/data/takalaya/musique-dev.v2.rkyv --source musique-dev \
        --verbe direct --n 30 --sortie poc/mesures/audit_lecteur_v2.direct.a-juger.tsv
    .venv/bin/python poc/mesures/audit_lecteur_v2.py faits --source wikidata-test --n 40 --sortie poc/mesures/audit_lecteur_v2.faits.a-juger.tsv
    .venv/bin/python poc/mesures/audit_lecteur_v2.py conclure poc/mesures/audit_lecteur_v2.jugements.tsv

À quoi ça sert : les bancs ne jugent que les faits de leur corrigé ; un fait faux écrit sur un sujet que le corrigé ne demande pas leur
échappe (§8.9 : 2 événements `direct{…}` justes sur 30 dans la base de MuSiQue, presque tous écrits par le lecteur par phrase). Ici on tire
au sort des écritures et on les lit dans leur paragraphe.

Exemple : `evenements --verbe direct` sur la base musique-dev du lecteur V2 → 30 lignes « direct-007 \t direct{agent: joni mitchell,
patient: little green} \t \t Little Green (song) \t « Little Green » is a song written by Joni Mitchell … » ; on remplit la troisième colonne
(juste, faux, incertain) et une justification ; `conclure` compte.

Ce qu'il fait :
- `evenements` : les événements d'un verbe dans la base (`occurrences_all` de la tête, compte > 0), tirés au sort (`--graine`), avec le
  titre de leur document (`provenance`) et les phrases de ce document qui nomment un de leurs participants ; `--temoin` : seulement ceux
  qu'une base témoin n'a pas (les écritures nouvelles) ;
- `faits` : les faits que la passe du lecteur V2 a écrits pour une source (`analyse/<source>/lecteur_paragraphe_v2/`), au-dessus de leur
  seuil, tirés au sort, avec la phrase du document qui nomme l'objet ;
- `conclure` : par groupe (le préfixe de l'identifiant : « direct », « faits »…), justes / faux / incertains et la part de justes parmi les
  jugés.
"""

from __future__ import annotations

import argparse
import gzip
import json
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

DONNEES = RACINE_POC / "data"
JUGEMENTS = ("juste", "faux", "incertain")


def documents_par_titre(source: str) -> dict[str, list[str]]:
    """Les textes du corpus d'une source, par titre (MuSiQue a jusqu'à 42 paragraphes sous un même titre)."""
    titres = (DONNEES / "corpus" / f"{source}.titres.txt").read_text(encoding="utf-8").split("\n")
    sortie: dict[str, list[str]] = defaultdict(list)
    with open(DONNEES / "corpus" / f"{source}.txt", encoding="utf-8") as f:
        for titre, texte in zip(titres, f):
            sortie[titre].append(texte.rstrip("\n"))
    return sortie


def phrases_qui_nomment(textes: list[str], noms: list[str], maximum: int = 2) -> list[str]:
    """Les phrases des textes qui contiennent un mot porteur (4 lettres et plus) d'un des noms, au plus `maximum`.
    Exemple : (« Little Green is a song written by Joni Mitchell. It … », [« joni mitchell »]) → [« Little Green is a song written by Joni
    Mitchell. »]."""
    mots = {m for n in noms for m in re.findall(r"\w{4,}", n.lower())}
    sortie = []
    for texte in textes:
        for phrase in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"“(])", texte):
            if mots & set(re.findall(r"\w{4,}", phrase.lower())):
                sortie.append(phrase.strip()[:400])
                if len(sortie) >= maximum:
                    return sortie
    return sortie


def evenements_du_verbe(base, verbe: str) -> list[int]:
    """Les événements de la base dont la tête est `verbe` et le compte > 0."""
    tete = base.id(verbe)
    if tete is None:
        return []
    return [e for e in base.occurrences_all(tete) if base.head(e) == tete and (base.compound_count(e) or 0) > 0]


def tirer_evenements(base, source: str, verbe: str, n: int, graine: int, temoin=None) -> list[dict]:
    """`n` événements du verbe tirés au sort (sans ceux du témoin s'il est donné), avec leur document et leurs phrases (voir l'en-tête)."""
    evenements = evenements_du_verbe(base, verbe)
    deja = {temoin.render(e) for e in evenements_du_verbe(temoin, verbe)} if temoin is not None else set()
    candidats = [e for e in evenements if base.render(e) not in deja]
    random.Random(graine).shuffle(candidats)
    docs = documents_par_titre(source)
    sortie = []
    for e in candidats[:n]:
        titres = [base.name(p) for p in base.provenance(e)[:2]]
        noms = [base.name(p) or "" for _, p in base.parts(e)]
        textes = [t for titre in titres for t in docs.get(titre, [])]
        sortie.append({"id": f"{verbe}-{len(sortie):03d}", "fait": base.render(e), "source": " | ".join(t or "" for t in titres),
                       "phrases": " ‖ ".join(phrases_qui_nomment(textes, [x for x in noms if x not in (t.lower() for t in titres)]) or
                                              phrases_qui_nomment(textes, noms))})
    return sortie


def tirer_faits(source: str, n: int, graine: int, dossier: str = "lecteur_paragraphe_v2") -> list[dict]:
    """`n` faits de la passe du lecteur V2 sur une source, au-dessus de leur seuil, tirés au sort, avec la phrase qui nomme l'objet."""
    racine = DONNEES / "analyse" / source / dossier
    seuils = json.loads((racine / "seuils.json").read_text(encoding="utf-8"))["seuils"]
    faits = []
    for chemin in sorted(racine.glob("part*.jsonl.gz")):
        with gzip.open(chemin, "rt", encoding="utf-8") as f:
            for ligne in f:
                d = json.loads(ligne)
                for sujet, relation, objet, genre, confiance in d["faits"]:
                    if confiance >= seuils.get(relation, 2.0):
                        faits.append((d["titre"], sujet, relation, objet, genre, confiance))
    random.Random(graine).shuffle(faits)
    docs = documents_par_titre(source)
    sortie = []
    for titre, sujet, relation, objet, genre, confiance in faits[:n]:
        s = titre if sujet == "titre" else sujet
        sortie.append({"id": f"faits-{len(sortie):03d}", "fait": f"({s}, {relation}, {objet}) {confiance:.2f}", "source": titre,
                       "phrases": " ‖ ".join(phrases_qui_nomment(docs.get(titre, []), [objet]))})
    return sortie


def ecrire_a_juger(lignes: list[dict], chemin: Path) -> None:
    """Le fichier à remplir : « id \t fait \t (jugement) \t source \t phrases »."""
    with open(chemin, "w", encoding="utf-8") as f:
        f.write("# id\tfait\tjuste|faux|incertain\tsource\tphrases (puis la justification)\n")
        for x in lignes:
            f.write(f"{x['id']}\t{x['fait']}\t\t{x['source']}\t{x['phrases']}\n")


def conclure(chemin: Path) -> dict:
    """Par groupe (préfixe de l'identifiant avant le dernier tiret), les comptes de jugements et la part de justes parmi juste + faux.
    Exemple : 27 « juste », 3 « faux » dans le groupe « direct » → {"direct": {"juste": 27, "faux": 3, "precision": 0.9}}."""
    groupes: dict[str, Counter] = defaultdict(Counter)
    for ligne in open(chemin, encoding="utf-8"):
        if not ligne.strip() or ligne.startswith("#"):
            continue
        champs = ligne.rstrip("\n").split("\t")
        jugement = champs[2].strip()
        if jugement not in JUGEMENTS:
            raise ValueError(f"jugement inconnu pour {champs[0]} : {jugement!r}")
        groupes[champs[0].rsplit("-", 1)[0]][jugement] += 1
    return {g: dict(c) | {"precision": round(c["juste"] / max(1, c["juste"] + c["faux"]), 3)} for g, c in groupes.items()}


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sous = p.add_subparsers(dest="commande", required=True)
    e = sous.add_parser("evenements")
    e.add_argument("--base", type=Path, required=True)
    e.add_argument("--temoin", type=Path, default=None)
    e.add_argument("--source", required=True)
    e.add_argument("--verbe", required=True)
    f = sous.add_parser("faits")
    f.add_argument("--source", required=True)
    f.add_argument("--dossier", default="lecteur_paragraphe_v2")
    for x in (e, f):
        x.add_argument("--n", type=int, default=30)
        x.add_argument("--graine", type=int, default=26)
        x.add_argument("--sortie", type=Path, required=True)
    c = sous.add_parser("conclure")
    c.add_argument("jugements", type=Path)
    a = p.parse_args(argv)
    if a.commande == "conclure":
        print(json.dumps(conclure(a.jugements), ensure_ascii=False, indent=1))
        return
    if a.commande == "evenements":
        import takalaya
        # `Archive.open` (second audit d'optimisation §1.6) : lecture seule, par mmap, sans copier les bases en mémoire.
        temoin = takalaya.Archive.open(str(a.temoin)) if a.temoin else None
        lignes = tirer_evenements(takalaya.Archive.open(str(a.base)), a.source, a.verbe, a.n, a.graine, temoin)
    else:
        lignes = tirer_faits(a.source, a.n, a.graine, a.dossier)
    ecrire_a_juger(lignes, a.sortie)
    print(f"{len(lignes)} lignes écrites dans {a.sortie}")


if __name__ == "__main__":
    main()
