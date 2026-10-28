"""Les parts d'analyse en binaire : la même suite de documents que `partNNNN.gz` (texte gzip), relue sans découper ni convertir de texte.

À quoi ça sert : relire une part texte, c'est décompresser (1,5 s pour la part 1 de Wikipédia, 4 546 articles, 6 068 727 mots), puis
découper chaque mot en sept champs et convertir le gouverneur en entier (`analyse._decoder`, 19,9 s en tout, construction des `Mot`
comprise). La forme binaire garde, par bloc de documents, les sept champs de chaque mot déjà séparés (un pickle compressé par zlib) :
relire ne fait plus que décompresser, `pickle.loads` (du C) et construire les `Mot`.

Exemple : `data/analyse/wikipedia/part0001.gz` → `data/analyse/wikipedia/binaire/part0001.mots` (un sous-dossier : `part*.gz` dans le
dossier même serait pris pour une part d'analyse). La part texte n'est jamais modifiée ni supprimée : la binaire est écrite à côté
(`convertir_part`, fichier provisoire renommé à la fin), vérifiée document par document contre la texte (`verifier_part`), et n'est lue
que si elle porte la taille et la date de modification de la part texte dont elle vient (`chemin_binaire_valide`) ; sinon la part texte
est relue comme avant. `CORTEX_SANS_BINAIRE=1` force la relecture du texte.

Le fichier :
  - `MOTS1\\n`, la longueur de l'en-tête (8 octets), l'en-tête (pickle) : {"source": [taille, mtime_ns] de la part texte, "documents":
    nombre, "blocs": [[premier document, décalage en octets, longueur], …]} ;
  - puis les blocs, chacun zlib(pickle(liste de documents)), un document étant une liste de tuples (forme, base, categorie, relation,
    gouverneur, traits, prefixe) — l'ordre des champs de `Mot`. Les chaînes égales d'un bloc sont rendues identiques avant le pickle, qui
    ne les écrit alors qu'une fois.
Un bloc fait au plus `DOCUMENTS_PAR_BLOC` documents : une tranche (`lire_binaire(chemin, debut, fin)`) ne décompresse que ses blocs.
"""

from __future__ import annotations

import os
import pickle
import zlib
from collections.abc import Iterator
from pathlib import Path

MAGIQUE = b"MOTS1\n"
DOSSIER_BINAIRE = "binaire"
DOCUMENTS_PAR_BLOC = 64
NIVEAU_ZLIB = 1


def chemin_binaire(part: Path) -> Path:
    """`…/wikipedia/part0001.gz` → `…/wikipedia/binaire/part0001.mots`."""
    part = Path(part)
    return part.parent / DOSSIER_BINAIRE / (part.name.removesuffix(".gz") + ".mots")


def _signature(part: Path) -> list[int]:
    st = Path(part).stat()
    return [st.st_size, st.st_mtime_ns]


def _lire_entete(f) -> dict | None:
    if f.read(len(MAGIQUE)) != MAGIQUE:
        return None
    n = int.from_bytes(f.read(8), "little")
    return pickle.loads(f.read(n))


def chemin_binaire_valide(part: Path) -> Path | None:
    """La part binaire de `part` si elle existe et vient de la part texte telle qu'elle est (même taille, même date) ; sinon None."""
    if os.environ.get("CORTEX_SANS_BINAIRE") == "1":
        return None
    binaire = chemin_binaire(part)
    try:
        with open(binaire, "rb") as f:
            entete = _lire_entete(f)
        return binaire if entete is not None and entete.get("source") == _signature(part) else None
    except (OSError, EOFError, pickle.UnpicklingError, ValueError):
        return None


def _bloc(documents: list[list[tuple]]) -> bytes:
    """Un bloc : les chaînes égales rendues identiques (un seul objet), puis pickle et zlib."""
    uniques: dict[str, str] = {}
    propres = [[tuple(uniques.setdefault(c, c) if isinstance(c, str) else c for c in mot) for mot in doc] for doc in documents]
    return zlib.compress(pickle.dumps(propres, protocol=pickle.HIGHEST_PROTOCOL), NIVEAU_ZLIB)


def convertir_part(part: Path, documents_par_bloc: int = DOCUMENTS_PAR_BLOC) -> dict:
    """Écrit la part binaire de `part` (part texte relue par `analyse.lire_analyse_texte`) ; rend {documents, octets, octets_texte}.
    Écriture atomique : un fichier provisoire renommé à la fin. La part texte n'est pas touchée."""
    from cortex.analyse import lire_analyse_texte
    part = Path(part)
    sortie = chemin_binaire(part)
    sortie.parent.mkdir(exist_ok=True)
    signature = _signature(part)
    blocs: list[bytes] = []
    index: list[list[int]] = []
    courant: list[list[tuple]] = []
    n = 0
    for mots in lire_analyse_texte(part):
        courant.append([(m.forme, m.base, m.categorie, m.relation, m.gouverneur, m.traits, m.prefixe) for m in mots])
        n += 1
        if len(courant) >= documents_par_bloc:
            blocs.append(_bloc(courant))
            index.append([n - len(courant)])
            courant = []
    if courant:
        blocs.append(_bloc(courant))
        index.append([n - len(courant)])
    # l'en-tête a besoin des décalages, qui dépendent de sa propre longueur : décalages relatifs au début des blocs
    position = 0
    for entree, b in zip(index, blocs):
        entree += [position, len(b)]
        position += len(b)
    entete = pickle.dumps({"source": signature, "documents": n, "blocs": index}, protocol=pickle.HIGHEST_PROTOCOL)
    provisoire = sortie.with_name(sortie.name + ".partiel")
    with open(provisoire, "wb") as f:
        f.write(MAGIQUE)
        f.write(len(entete).to_bytes(8, "little"))
        f.write(entete)
        for b in blocs:
            f.write(b)
    if _signature(part) != signature:   # la part texte a changé pendant la conversion : on ne garde rien
        provisoire.unlink()
        raise RuntimeError(f"{part} a changé pendant la conversion")
    provisoire.replace(sortie)
    return {"documents": n, "octets": sortie.stat().st_size, "octets_texte": signature[0]}


def lire_binaire(chemin: Path, debut: int = 0, fin: int | None = None) -> Iterator[list]:
    """Les documents `debut` … `fin − 1` d'une part binaire (tous par défaut), en listes de `Mot`. Seuls les blocs de la tranche sont lus."""
    from cortex.extraction import Mot
    with open(chemin, "rb") as f:
        entete = _lire_entete(f)
        if entete is None:
            raise ValueError(f"{chemin} : pas une part binaire")
        origine = f.tell()
        total = entete["documents"]
        fin = total if fin is None else min(fin, total)
        blocs = entete["blocs"]
        for i, (premier, decalage, longueur) in enumerate(blocs):
            if premier >= fin:
                return
            dernier = blocs[i + 1][0] if i + 1 < len(blocs) else total
            if dernier <= debut:
                continue
            f.seek(origine + decalage)
            documents = pickle.loads(zlib.decompress(f.read(longueur)))
            for k, doc in enumerate(documents, premier):
                if debut <= k < fin:
                    yield [Mot(*mot) for mot in doc]


def verifier_part(part: Path) -> dict:
    """Relit la part texte et la part binaire, document par document, et compare les `Mot` (tous leurs champs). Rend {documents,
    differents} ; `differents` doit être 0."""
    from cortex.analyse import lire_analyse_texte
    n = differents = 0
    binaire = chemin_binaire(part)
    for a, b in zip(lire_analyse_texte(part), lire_binaire(binaire), strict=True):
        n += 1
        differents += a != b
    return {"documents": n, "differents": differents}


def main(argv: list[str] | None = None) -> None:
    """`python -m cortex.parts_binaires data/analyse/wikipedia [--processus 16]` : convertit puis vérifie chaque part d'un dossier ; une
    part dont la binaire est déjà valide n'est pas refaite. Les parts texte restent en place."""
    import argparse
    import json
    import multiprocessing
    p = argparse.ArgumentParser(description=main.__doc__)
    p.add_argument("dossier", type=Path)
    p.add_argument("--processus", type=int, default=8)
    p.add_argument("--parts-max", type=int, default=None)
    args = p.parse_args(argv)
    parts = sorted(args.dossier.glob("part*.gz"))[:args.parts_max]
    with multiprocessing.get_context("fork").Pool(args.processus) as pool:
        rapports = pool.map(_convertir_et_verifier, [str(x) for x in parts])
    total = {"parts": len(rapports), "documents": sum(r["documents"] for r in rapports),
             "differents": sum(r["differents"] for r in rapports), "octets": sum(r["octets"] for r in rapports),
             "octets_texte": sum(r["octets_texte"] for r in rapports), "refaites": sum(r["refaite"] for r in rapports)}
    print(json.dumps(total, ensure_ascii=False))
    if total["differents"]:
        raise SystemExit("des documents diffèrent : les parts binaires fautives sont à supprimer (les parts texte font foi)")


def _convertir_et_verifier(part: str) -> dict:
    refaite = chemin_binaire_valide(Path(part)) is None
    octets = convertir_part(Path(part)) if refaite else {"octets": chemin_binaire(Path(part)).stat().st_size,
                                                         "octets_texte": Path(part).stat().st_size}
    verification = verifier_part(Path(part))
    if verification["differents"]:
        chemin_binaire(Path(part)).unlink()   # une binaire fausse n'est jamais laissée : la part texte reste la seule lue
    return {**verification, "octets": octets["octets"], "octets_texte": octets["octets_texte"], "refaite": refaite}


if __name__ == "__main__":
    main()
