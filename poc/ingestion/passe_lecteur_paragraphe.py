#!/usr/bin/env python3
"""La passe du lecteur au niveau du paragraphe : ses faits prédits d'avance pour tous les documents d'une source, dans UN processus sur la carte.

    .venv/bin/python poc/ingestion/passe_lecteur_paragraphe.py --source 2wiki-contextes     # le lecteur V2 → lecteur_paragraphe_v2/
    .venv/bin/python poc/ingestion/passe_lecteur_paragraphe.py --source 2wiki-contextes --modele poc/data/modeles/lecteur_paragraphe.pt
                                                                                            # le lecteur V1 (témoin) → lecteur_paragraphe/

À quoi ça sert : la règle `regles/lecteur_paragraphe.py` tourne dans les ouvriers de l'ingestion, qui ne doivent pas tenir chacun un modèle
sur la carte (le 26 octobre 2026, douze copies du lecteur par phrase ont fait déborder les 16 Go : `passe_lecteur.py`). Ici, le modèle lit
une fois chaque document de la source — le texte brut du corpus (`data/corpus/<source>.txt`, une ligne par document, alignée sur
`<source>.titres.txt` et sur les parts d'analyse par `data/analyse/<source>/comptes.json`) — et écrit, à côté des parts,
`lecteur_paragraphe/partNNNN.jsonl.gz` : une ligne par document (son rang dans la part, son titre, ses faits). Un fait = le sujet (« titre »
quand c'est l'entité 0, sinon le nom représentant de l'entité), la relation, le texte de l'objet, le genre de l'objet (nom ou date), la
confiance. Les faits sont gardés dès `CONFIANCE_GARDEE` : les seuils du modèle (`lecteur_paragraphe/seuils.json`) s'appliquent à l'ingestion,
pour qu'un autre calage ne demande pas une autre passe.

Le lecteur par phrase doit, lui, refaire le chemin de l'ingestion jusqu'à sa règle (ses candidats sont des paires de mots analysés) ; celui-ci
lit le texte, sans spaCy ni règles : aucun ouvrier n'est nécessaire, et aucun document ne peut faire planter une règle (`operations_sures`
reste la garde de l'ingestion elle-même).

Exemple : `--source 2wiki-contextes` → 512 fichiers `…/2wiki-contextes/lecteur_paragraphe/part0000.jsonl.gz` …, 54 957 documents ; la ligne
du document 0 de la part 0 : {"document": 0, "titre": "Xawery Żuławski", "faits": [["titre", "date of birth", "22 December 1971", "date",
0.99], ["titre", "mother", "Małgorzata Braunek", "nom", 0.97], …]}. Reprenable : une part déjà écrite pour le même modèle (chemin, taille,
date) n'est pas refaite.
"""

from __future__ import annotations

import argparse
import gzip
import itertools
from collections.abc import Iterator
import json
import os
import re
import sys
import time
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from ingestion.lecteur_paragraphe import CHEMIN_MODELE_DEFAUT, LecteurParagraphe  # noqa: E402

DONNEES = RACINE_POC / "data"
DOSSIER = "lecteur_paragraphe"          # <dossier des parts>/lecteur_paragraphe/part0007.jsonl.gz (le lecteur V1)
DOSSIER_V2 = "lecteur_paragraphe_v2"    # le lecteur V2 (PLAN §8.16)
CHEMIN_MODELE_V2 = DONNEES / "modeles" / "lecteur_paragraphe_v2.pt"
MODELE_PAR_DEFAUT = CHEMIN_MODELE_V2 if CHEMIN_MODELE_V2.exists() else CHEMIN_MODELE_DEFAUT
FICHIER_SEUILS = "seuils.json"
CONFIANCE_GARDEE = 0.3
LONGUEUR_A_DECOUPER = 3000              # caractères : un document plus long est lu paragraphe par paragraphe (`morceaux_du_document`)


def morceaux_du_document(texte: str, longueur: int = LONGUEUR_A_DECOUPER) -> list[str]:
    """Les morceaux qu'un lecteur lit d'un document : le document entier s'il a au plus `longueur` caractères (un paragraphe de 2Wiki, de
    MuSiQue), sinon ses paragraphes de prose tels que le jeu V2 les a découpés (`jeux/wikidata_aligner.decouper_paragraphes` : deux espaces
    ou plus après une ponctuation de fin séparent deux paragraphes ; un titre de section, une liste, la ligne des catégories sont écartés).
    À quoi ça sert : le lecteur V2 a appris sur ces paragraphes (médiane 249 caractères) ; un article entier de Wikipédia (jusqu'à 100 000
    caractères) ne tenait pas en mémoire sur la carte par lots de 64, et ses lignes qui ne sont pas de la prose, qu'il n'a jamais vues, lui
    faisaient écrire des faits faux (« 1949 births Living people … Nicolaus Copernicus University in Toruń alumni » lu (Nicolaus Copernicus
    University, located in, Toruń) dans l'article d'un député).
    Exemple : « Anarchism is a philosophy of the left wing.  History  Humans have lived without states for a long time.  1984 births
    Living people » (plus de 3 000 caractères) → [« Anarchism is a philosophy of the left wing. », « Humans have lived without states for a
    long time. »]."""
    if len(texte) <= longueur:
        return [texte]
    from jeux.wikidata_aligner import decouper_paragraphes
    return [texte[d:f] for d, f in decouper_paragraphes(texte)]


MOTS_SANS_NOM = frozenset({"the", "a", "an", "of", "and", "his", "her", "its", "their", "this", "that"})


def objet_lisible(objet: str, genre: str) -> bool:
    """Un objet de genre « nom » qui nomme quelque chose : au moins un mot de deux lettres qui n'est pas un mot outil. Exemple : « the »,
    « 45 » (lu dans « 1:45.009 »), « A. » → faux ; « Toruń », « ice hockey » → vrai. Les dates et les valeurs passent toujours."""
    if genre != "nom":
        return True
    return any(len(m) >= 2 and m.lower() not in MOTS_SANS_NOM for m in re.findall(r"[^\W\d_]+", objet))


def identite_du_modele(chemin: Path) -> dict:
    """Ce qui distingue un fichier de modèle d'un autre pour la reprise : chemin résolu, taille, date de modification."""
    st = chemin.stat()
    return {"chemin": str(chemin.resolve()), "taille": st.st_size, "mtime": int(st.st_mtime)}


def faits_de_la_lecture(lecture) -> list[list]:
    """Les faits d'une lecture au format du fichier : [sujet (« titre » ou le nom), relation, texte de l'objet, genre de l'objet, confiance].

    Exemple : la lecture de « Pervert! » (entités 0 = le titre, 2 = « Jonathan Yudis ») et le fait (0, director, 2, 0.991) →
    [["titre", "director", "Jonathan Yudis", "nom", 0.991]]. Le genre est « date » quand l'entité de l'objet est une date."""
    sortie = []
    for h, r, t, c in lecture.faits:
        sujet = "titre" if h == 0 else lecture.entites[h]["nom"]
        objet = lecture.entites[t]
        genre = objet["genre"] if objet["genre"] in ("date", "valeur") else "nom"
        sortie.append([sujet, r, objet["nom"], genre, round(float(c), 4)])
    return sortie


def lire_les_documents(lecteur, docs: list[tuple[str, str]], lot: int, decouper: bool) -> list[list[list]]:
    """Les faits de chaque document (titre, texte) : lu entier, ou par morceaux (`morceaux_du_document`) dont les faits sont réunis — un
    même fait (sujet, relation, objet, genre) lu dans deux morceaux garde sa plus haute confiance. Avec `decouper` (le lecteur V2), un objet
    illisible (`objet_lisible`) n'est pas gardé."""
    if not decouper:
        return [faits_de_la_lecture(lecture) for lecture in lecteur.lire(docs, lot=lot)]
    morceaux, origine = [], []
    for k, (titre, texte) in enumerate(docs):
        for m in morceaux_du_document(texte):
            morceaux.append((titre, m))
            origine.append(k)
    reunis: list[dict] = [{} for _ in docs]
    for k, lecture in zip(origine, lecteur.lire(morceaux, lot=lot)):
        for fait in faits_de_la_lecture(lecture):
            if not objet_lisible(fait[2], fait[3]):
                continue
            cle = tuple(fait[:4])
            if cle not in reunis[k] or reunis[k][cle][4] < fait[4]:
                reunis[k][cle] = fait
    return [list(r.values()) for r in reunis]


def documents_par_part(source: str, parts_max: int | None = None) -> tuple[list[Path], Iterator[list[tuple[str, str]]]]:
    """Les parts d'analyse d'une source et, pour chacune, ses documents (titre, texte) dans l'ordre, depuis le corpus et `comptes.json`.
    Exemple : 2wiki-contextes → 512 parts ; la part 0 a 106 documents, le premier (« Xawery Żuławski », « Xawery Żuławski (born … »).
    Les documents viennent part par part (un itérateur) et seulement pour les `parts_max` premières parts : la liste de tous les documents
    d'avant le 28 octobre 2026 tenait tout le corpus en mémoire (19 Go pour Wikipédia anglais), même avec `--parts-max`."""
    dossier = DONNEES / "analyse" / source
    from ingestion.vers_takalaya import comptes_par_part   # calcule et met en cache comptes.json s'il manque (2wiki-tout n'en avait pas)
    comptes = comptes_par_part(dossier, processus=32)
    if parts_max:
        comptes = comptes[:parts_max]
    parts = [dossier / f"part{k:04d}.gz" for k in range(len(comptes))]
    chemin_titres = DONNEES / "corpus" / f"{source}.titres.txt"
    chemin_corpus = DONNEES / "corpus" / f"{source}.txt"

    def documents() -> Iterator[list[tuple[str, str]]]:
        with open(chemin_corpus, encoding="utf-8") as f, open(chemin_titres, encoding="utf-8") as t:
            for n in comptes:
                docs = []
                for _ in range(n):
                    texte = f.readline().rstrip("\n")
                    titre = t.readline()
                    docs.append((titre.rstrip("\n") if titre else "", texte))
                yield docs
    return parts, documents()


_LECTEUR_DE_L_OUVRIER: dict = {}


def _init_lecteur(chemin_modele: str, lot: int, decouper: bool, fraction_carte: float | None) -> None:
    """Un lecteur de la passe dans son processus : le modèle chargé une fois (sur la carte s'il y en a une), sa part de la mémoire de la
    carte bornée (`torch.cuda.set_per_process_memory_fraction`), les seuils à `CONFIANCE_GARDEE` comme dans `passe`."""
    import torch
    if fraction_carte and torch.cuda.is_available():
        torch.cuda.set_per_process_memory_fraction(fraction_carte)
    lecteur = LecteurParagraphe.charger(Path(chemin_modele))
    lecteur.seuils = {r: CONFIANCE_GARDEE for r in lecteur.schema.relations if r != lecteur.schema.autre}
    _LECTEUR_DE_L_OUVRIER.update(lecteur=lecteur, lot=lot, decouper=decouper)


def _lire_une_part(docs: list[tuple[str, str]]) -> list[list[list]]:
    """Les faits des documents d'une part, dans un processus lecteur (`_init_lecteur`) : `lire_les_documents` sur la part entière, donc
    les mêmes lots que dans le processus principal."""
    o = _LECTEUR_DE_L_OUVRIER
    return lire_les_documents(o["lecteur"], docs, o["lot"], o["decouper"])


def _en_ordre_borne(bassin, taches, en_vol: int):
    """Les résultats de `_lire_une_part` sur `taches` (un itérateur), dans l'ordre, au plus `en_vol` parts lues d'avance : `Pool.imap`
    lirait tout le corpus d'un coup pour remplir sa file. Exemple : 512 parts, 2 lecteurs → 4 parts en mémoire au plus."""
    from collections import deque
    attente: deque = deque()
    for docs in taches:
        attente.append(bassin.apply_async(_lire_une_part, (docs,)))
        if len(attente) >= en_vol:
            yield attente.popleft().get()
    while attente:
        yield attente.popleft().get()


def passe(source: str, chemin_modele: Path, lot: int = 64, refaire: bool = False, parts_max: int | None = None,
          dossier_sortie: str | None = None, decouper: bool | None = None, processus: int = 1,
          fraction_carte: float | None = None) -> dict:
    """La passe entière ; rend le rapport (documents, faits, durée, paragraphes par seconde). `dossier_sortie` : le sous-dossier des parts
    où écrire (`lecteur_paragraphe_v2` pour le lecteur V2, que la règle lit avec `CORTEX_LECTEUR_PARAGRAPHE_DOSSIER`) ; `decouper` : lire
    les documents longs par paragraphes (par défaut : oui pour un modèle V2, non pour le V1, qui lit comme avant). Sans `dossier_sortie` :
    `DOSSIER_V2` pour un modèle V2, `DOSSIER` pour un V1 (les prédictions V1 de la base témoin ne sont jamais écrasées par un V2).
    `processus` > 1 (28 octobre 2026, audit d'optimisation n° 10) : autant de lecteurs, chacun dans son processus avec sa copie du modèle
    sur la carte (`fraction_carte` de sa mémoire au plus), lisent chacun des parts entières ; le principal écrit les fichiers dans l'ordre
    des parts. Une part est lue par un seul lecteur, avec les mêmes lots : les faits sont les mêmes qu'avec un seul processus (vérifié par
    comparaison des fichiers). Mesuré sur 40 parts de 2wiki-contextes : la préparation sur le processeur (découpage en jetons, paires de
    mentions, tableaux) et les petits calculs sur la carte d'un seul lecteur laissaient la carte attendre."""
    lecteur = LecteurParagraphe.charger(chemin_modele)
    dossier_sortie = dossier_sortie or (DOSSIER if lecteur.schema.nom == "v1" else DOSSIER_V2)
    dossier = DONNEES / "analyse" / source / dossier_sortie
    dossier.mkdir(exist_ok=True)
    chemin_etat = dossier / FICHIER_SEUILS
    identite = identite_du_modele(chemin_modele)
    etat = json.loads(chemin_etat.read_text(encoding="utf-8")) if chemin_etat.exists() else {}
    if refaire or etat.get("modele") != identite:
        etat = {"modele": identite, "parts": {}}
    relations = [r for r in lecteur.schema.relations if r != lecteur.schema.autre]
    decouper = lecteur.schema.nom != "v1" if decouper is None else decouper
    etat["schema"] = lecteur.schema.nom                                          # la règle écrit les relations V2 seulement d'un modèle V2
    etat["seuils"] = {r: float(lecteur.seuils.get(r, 2.0)) for r in relations}
    etat["precision_validation"] = lecteur.infos.get("precision_validation", {})   # pour l'arbitrage entre les deux lecteurs
    lecteur.seuils = {r: CONFIANCE_GARDEE for r in relations}       # tout garder dès 0,3 ; les vrais seuils s'appliquent à l'ingestion
    parts, documents = documents_par_part(source, parts_max)
    t0 = time.time()
    n_docs = n_faits = 0
    a_lire = ((part, docs) for part, docs in zip(parts, documents) if not etat["parts"].get(part.name.removesuffix(".gz")))
    if processus > 1:
        import multiprocessing
        del lecteur   # chaque processus lecteur charge le sien ; le principal ne garde rien sur la carte
        import gc
        gc.collect()
        try:
            import torch
            torch.cuda.empty_cache()
        except Exception:   # noqa: BLE001 — sans carte, rien à rendre
            pass
        bassin = multiprocessing.get_context("spawn").Pool(processus, initializer=_init_lecteur,
                                                           initargs=(str(chemin_modele), lot, decouper, fraction_carte))
        a_lire, pour_les_lecteurs = itertools.tee(a_lire)
        resultats = _en_ordre_borne(bassin, (docs for _, docs in pour_les_lecteurs), 2 * processus)
    else:
        bassin = None
        a_lire, pour_le_lecteur = itertools.tee(a_lire)   # deux lectures du même itérateur : sans `tee`, une part sur deux serait sautée
        resultats = (lire_les_documents(lecteur, docs, lot, decouper) for _, docs in pour_le_lecteur)
    for (part, docs), faits_par_document in zip(a_lire, resultats):
        nom = part.name.removesuffix(".gz")
        fichier = dossier / f"{nom}.jsonl.gz"
        temporaire = fichier.with_name(fichier.name + ".tmp")
        with gzip.open(temporaire, "wt", encoding="utf-8", compresslevel=3) as f:
            for k, ((titre, _), faits) in enumerate(zip(docs, faits_par_document)):
                n_faits += len(faits)
                f.write(json.dumps({"document": k, "titre": titre, "faits": faits}, ensure_ascii=False) + "\n")
        os.replace(temporaire, fichier)
        n_docs += len(docs)
        etat["parts"][nom] = len(docs)
        chemin_etat.write_text(json.dumps(etat, ensure_ascii=False, indent=1), encoding="utf-8")
    if bassin is not None:
        bassin.close()
        bassin.join()
    duree = time.time() - t0
    rapport = {"source": source, "parts": len(parts), "documents_lus": n_docs, "faits_gardes": n_faits, "duree_s": round(duree, 1),
               "documents_par_s": round(n_docs / max(duree, 1e-9), 1)}
    etat["rapport"] = rapport
    chemin_etat.write_text(json.dumps(etat, ensure_ascii=False, indent=1), encoding="utf-8")
    return rapport


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--source", default="2wiki-contextes")
    p.add_argument("--modele", type=Path, default=MODELE_PAR_DEFAUT)
    p.add_argument("--lot", type=int, default=64)
    p.add_argument("--parts-max", type=int, default=None)
    p.add_argument("--refaire", action="store_true")
    p.add_argument("--dossier", default=None, help="le sous-dossier des parts où écrire (défaut : lecteur_paragraphe_v2 pour un modèle V2, "
                                                  "lecteur_paragraphe pour un V1)")
    p.add_argument("--decouper", choices=("oui", "non"), default=None, help="lire les documents longs par paragraphes (défaut : selon le modèle)")
    p.add_argument("--processus", type=int, default=1, help="lecteurs en parallèle, une copie du modèle chacun (défaut 1)")
    p.add_argument("--fraction-carte", type=float, default=None,
                   help="part de la mémoire de la carte qu'un lecteur peut prendre (torch.cuda.set_per_process_memory_fraction)")
    a = p.parse_args(argv)
    decouper = None if a.decouper is None else a.decouper == "oui"
    print(json.dumps(passe(a.source, a.modele, a.lot, a.refaire, a.parts_max, a.dossier, decouper, a.processus, a.fraction_carte),
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
