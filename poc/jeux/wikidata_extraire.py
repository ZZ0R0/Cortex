#!/usr/bin/env python3
"""Extrait de Wikidata (dump « truthy ») et des tables de Wikipédia anglais ce qu'il faut pour aligner les faits sur le texte
(PLAN-INTELLECT §8.11 « Le jeu V2 Wikipédia × Wikidata », étapes 1 et 2).

    .venv/bin/python poc/jeux/wikidata_extraire.py titres            # tables enwiki → titre ↔ élément Wikidata (≈ 5 min)
    .venv/bin/python poc/jeux/wikidata_extraire.py proprietes        # type et libellé anglais de chaque propriété (SPARQL, 10 s)
    .venv/bin/python poc/jeux/wikidata_extraire.py dump --processus 40   # le dump en flux (≈ 760 Go décompressés), reprise par morceau
    .venv/bin/python poc/jeux/wikidata_extraire.py base               # les morceaux → une base SQLite compacte

À quoi ça sert : le corrigé d'ingestion V2 aligne chaque fait Wikidata d'un article (sujet S = l'élément Q de l'article, relation r,
objet O) sur le texte de l'article. Il faut donc, pour chaque article : son élément Q ; les faits de Q ; pour chaque objet O, ses
écritures (libellé anglais, alias anglais, titre de son article). Le dump « truthy » de Wikidata (43,6 Go en bz2) donne les faits de
meilleur rang et les libellés, mais PAS les liens vers les articles (sitelinks) : ceux-là viennent des tables `page`, `page_props`
(`wikibase_item`) et `redirect` de Wikipédia anglais.

Exemple : l'article « Xawery Żuławski » (ligne k de `wikipedia.titres.txt`) → page 1 234 567 → `wikibase_item` = Q8061542 ; dans le
dump, `<…/Q8061542> <…/prop/direct/P19> <…/Q270>` (place of birth = Warsaw), `<…/Q270> rdfs:label "Warsaw"@en`, alias « Warszawa ».

Ce qu'il fait :
- `titres` : lit les trois tables SQL (une ligne par n-uplet), garde l'espace de noms 0 ; écrit `extrait/enwiki_q.tsv` (Q, titre actuel,
  homonymie oui/non) pour chaque article qui a un élément, et `extrait/titres_qid.tsv` : pour chacun de nos 6 407 814 titres (instantané
  du 1er novembre 2023), l'élément trouvé et comment (directement, par une redirection — le titre a changé depuis —, ou pas du tout).
- `proprietes` : interroge le point SPARQL de Wikidata (type de chaque propriété : élément, date, quantité, chaîne, identifiant externe…)
  → `extrait/proprietes.tsv`. Les identifiants externes (10 683 propriétés sur 14 016), les URL, les fichiers, les coordonnées ne sont
  jamais écrits dans une phrase : écartés.
- `dump` : décompresse le dump en flux (indexed_bzip2, plusieurs fils), coupe en morceaux de 64 Mo à une fin de ligne, et chaque ouvrier
  garde les libellés et alias anglais (`@en` et `@mul`, le code « toutes langues » des noms de personnes depuis 2024) de tous les éléments,
  et les faits des éléments qui ont un article anglais ; un morceau fini est écrit `extrait/dump/faits-NNNNNN.tsv.gz` et
  `libelles-NNNNNN.tsv.gz` ; à la relance, les morceaux écrits sont sautés (le découpage est le même d'une passe à l'autre).
- `base` : rassemble les morceaux dans `wikidata_enwiki.sqlite` : tables `entite` (Q, titre), `nom` (Q, écriture, sorte), `fait`
  (Q sujet, propriété, sorte, valeur), `propriete` ; seuls les noms des éléments utiles (sujets ou objets d'un fait gardé) sont gardés.
"""

from __future__ import annotations

import argparse
import gzip
import json
import multiprocessing
import os
import re
import sqlite3
import sys
import time
from collections import Counter
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
DOSSIER = RACINE_POC / "data" / "jeux" / "wikidata"
EXTRAIT = DOSSIER / "extrait"
DUMP = DOSSIER / "latest-truthy.nt.bz2"
TITRES_CORPUS = RACINE_POC / "data" / "corpus" / "wikipedia.titres.txt"
BASE = DOSSIER / "wikidata_enwiki.sqlite"
TAILLE_MORCEAU = 64 << 20          # 64 Mio de texte décompressé par morceau : ~12 000 morceaux pour le dump entier
LANGUES_DES_NOMS = (b"en", b"mul")  # « mul » : le libellé valable dans toutes les langues (noms de personnes, depuis 2024)
# les types de propriété qu'une phrase peut écrire ; les autres (ExternalId, Url, CommonsMedia, GlobeCoordinate, Math…) sont écartés
TYPES_GARDES = {"WikibaseItem": "e", "Time": "t", "Quantity": "q", "String": "s", "Monolingualtext": "m"}

ENTITE = b"<http://www.wikidata.org/entity/"
DIRECT = b"<http://www.wikidata.org/prop/direct/P"
LIBELLE = b"<http://www.w3.org/2000/01/rdf-schema#label>"
ALIAS = b"<http://www.w3.org/2004/02/skos/core#altLabel>"
DATE_XSD = b"^^<http://www.w3.org/2001/XMLSchema#dateTime>"
DECIMAL_XSD = b"^^<http://www.w3.org/2001/XMLSchema#decimal>"


# ---------------------------------------------------------------------------------------------------------------------------------
# Les tables SQL de Wikipédia

VALEUR_SQL = re.compile(r"'((?:[^'\\]|\\.)*)'|(NULL)|(-?[0-9][0-9.e+-]*)")
ECHAPPEMENT_SQL = re.compile(r"\\(.)")


def valeurs_sql(ligne: str) -> list:
    """Les valeurs d'un n-uplet d'un dump MariaDB écrit une ligne par n-uplet : chaînes déséchappées, nombres, None.

    Exemple : « (12,'wikibase_item','Q6199',NULL), » → [12, 'wikibase_item', 'Q6199', None] ; « (5,0,'Rock_\\'n\\'_roll',1) » →
    [5, 0, "Rock_'n'_roll", 1].
    """
    sortie: list = []
    for m in VALEUR_SQL.finditer(ligne):
        chaine, nul, nombre = m.groups()
        if chaine is not None:
            sortie.append(ECHAPPEMENT_SQL.sub(lambda x: {"n": "\n", "t": "\t", "0": "\0"}.get(x.group(1), x.group(1)), chaine)
                          if "\\" in chaine else chaine)
        elif nul:
            sortie.append(None)
        else:
            sortie.append(int(nombre) if re.fullmatch(r"-?\d+", nombre) else float(nombre))
    return sortie


def lire_table_sql(chemin: Path):
    """Les n-uplets d'une table SQL compressée (une ligne « (…), » par n-uplet, format des dumps de Wikimedia depuis 2025).

    Exemple : `next(lire_table_sql(Path("enwiki-latest-page_props.sql.gz")))` → [10, 'expectshortpage', '', None].
    """
    with gzip.open(chemin, "rt", encoding="utf-8", errors="replace") as f:
        for ligne in f:
            if ligne.startswith("("):
                yield valeurs_sql(ligne)


def colonnes_sql(chemin: Path) -> list[str]:
    """Les noms des colonnes de la table, lus dans son `CREATE TABLE`. Exemple : page_props → ['pp_page', 'pp_propname', …]."""
    noms = []
    with gzip.open(chemin, "rt", encoding="utf-8", errors="replace") as f:
        dedans = False
        for ligne in f:
            if ligne.startswith("CREATE TABLE"):
                dedans = True
                continue
            if dedans:
                m = re.match(r"\s+`(\w+)`", ligne)
                if m:
                    noms.append(m.group(1))
                elif not ligne.startswith("  "):
                    return noms
    return noms


def titre_sql(titre: str) -> str:
    """Un titre de notre corpus (espaces) → l'écriture des tables SQL (soulignés). Exemple : « Xawery Żuławski » → « Xawery_Żuławski »."""
    return titre.replace(" ", "_")


def construire_titres(dossier: Path = DOSSIER, titres_corpus: Path = TITRES_CORPUS, extrait: Path = EXTRAIT) -> dict:
    """Relie nos titres aux éléments Wikidata par les tables de Wikipédia anglais (voir l'en-tête) ; écrit `enwiki_q.tsv` et
    `titres_qid.tsv` ; rend les comptes.

    Exemple : « Xawery Żuławski » → (Q8061542, « direct ») ; un article renommé depuis 2023, « Foo (band) » devenu « Foo (American band) » :
    la page « Foo_(band) » est une redirection vers « Foo_(American_band) », qui a l'élément → (Q…, « redirection »).
    Ce qu'elle fait : page (espace 0) → titre ↔ numéro et drapeau de redirection ; page_props → numéro → Q (et les pages d'homonymie) ;
    redirect → numéro de la redirection → titre cible ; puis chaque titre du corpus, directement ou en suivant une redirection.
    """
    debut = time.time()
    extrait.mkdir(parents=True, exist_ok=True)
    cols = colonnes_sql(dossier / "enwiki-latest-page.sql.gz")
    i_id, i_ns, i_titre, i_redir = (cols.index(c) for c in ("page_id", "page_namespace", "page_title", "page_is_redirect"))
    numero_du_titre: dict[str, int] = {}
    redirections: set[int] = set()
    for v in lire_table_sql(dossier / "enwiki-latest-page.sql.gz"):
        if v[i_ns] != 0:
            continue
        numero_du_titre[v[i_titre]] = v[i_id]
        if v[i_redir]:
            redirections.add(v[i_id])
    q_du_numero: dict[int, int] = {}
    homonymies: set[int] = set()
    for page, nom, valeur, *_ in lire_table_sql(dossier / "enwiki-latest-page_props.sql.gz"):
        if nom == "wikibase_item" and isinstance(valeur, str) and valeur.startswith("Q"):
            q_du_numero[page] = int(valeur[1:])
        elif nom == "disambiguation":
            homonymies.add(page)
    cible_de: dict[int, str] = {}
    cols_r = colonnes_sql(dossier / "enwiki-latest-redirect.sql.gz")
    i_from, i_rns, i_rtitre = (cols_r.index(c) for c in ("rd_from", "rd_namespace", "rd_title"))
    for v in lire_table_sql(dossier / "enwiki-latest-redirect.sql.gz"):
        if v[i_rns] == 0:
            cible_de[v[i_from]] = v[i_rtitre]
    comptes = Counter()
    with open(extrait / "enwiki_q.tsv", "w", encoding="utf-8") as f:
        for titre, numero in numero_du_titre.items():
            if numero in redirections or numero not in q_du_numero:
                continue
            f.write(f"{q_du_numero[numero]}\t{titre.replace('_', ' ')}\t{int(numero in homonymies)}\n")
            comptes["articles_enwiki_avec_element"] += 1
    with open(titres_corpus, encoding="utf-8") as entree, open(extrait / "titres_qid.tsv", "w", encoding="utf-8") as sortie:
        for rang, ligne in enumerate(entree):
            titre = ligne.rstrip("\n")
            q, comment = relier_titre(titre, numero_du_titre, redirections, q_du_numero, cible_de)
            comptes[comment] += 1
            sortie.write(f"{rang}\t{titre}\t{q or ''}\t{comment}\n")
            comptes["titres_du_corpus"] += 1
    comptes["pages_espace_0"] = len(numero_du_titre)
    comptes["redirections_espace_0"] = len(redirections)
    comptes["pages_d_homonymie"] = len(homonymies)
    stats = dict(comptes) | {"duree_s": round(time.time() - debut, 1)}
    (extrait / "titres.stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=1), encoding="utf-8")
    return stats


def relier_titre(titre: str, numero_du_titre: dict[str, int], redirections: set[int], q_du_numero: dict[int, int],
                 cible_de: dict[int, str]) -> tuple[int | None, str]:
    """L'élément Wikidata d'un titre du corpus, et comment on l'a trouvé : « direct », « redirection » (jusqu'à deux sauts),
    « page_sans_element » (la page existe mais n'a pas d'élément), « aucun » (plus de page de ce titre).

    Exemple : (« Anarchism », {"Anarchism": 12}, ∅, {12: 6199}, {}) → (6199, « direct »).
    """
    numero = numero_du_titre.get(titre_sql(titre))
    if numero is None:
        # la première lettre d'un titre est toujours en majuscule dans les tables
        numero = numero_du_titre.get(titre_sql(titre[:1].upper() + titre[1:]))
    if numero is None:
        return None, "aucun"
    sauts = 0
    while numero in redirections and sauts < 2:
        cible = cible_de.get(numero)
        numero = numero_du_titre.get(cible) if cible else None
        sauts += 1
        if numero is None:
            return None, "aucun"
    if numero in redirections:
        return None, "aucun"
    q = q_du_numero.get(numero)
    if q is None:
        return None, "page_sans_element"
    return q, "direct" if sauts == 0 else "redirection"


# ---------------------------------------------------------------------------------------------------------------------------------
# Les propriétés

REQUETE_PROPRIETES = ('SELECT ?p ?type ?label WHERE { ?p wikibase:propertyType ?type . '
                      'OPTIONAL { ?p rdfs:label ?label FILTER(lang(?label)="en") } }')


def telecharger_proprietes(extrait: Path = EXTRAIT) -> dict:
    """Le type et le libellé anglais de chaque propriété Wikidata (point SPARQL), écrits dans `proprietes.tsv` (Pid, type, libellé).

    Exemple : P19 → (WikibaseItem, « place of birth ») ; P569 → (Time, « date of birth ») ; P214 → (ExternalId, « VIAF ID »).
    """
    import csv
    import io

    import requests

    extrait.mkdir(parents=True, exist_ok=True)
    r = requests.post("https://query.wikidata.org/sparql", data={"query": REQUETE_PROPRIETES},
                      headers={"Accept": "text/csv", "User-Agent": "Cortex-POC/0.1 (recherche ; robinfelez@gmail.com)"}, timeout=300)
    r.raise_for_status()
    types = Counter()
    lignes = []
    for x in csv.DictReader(io.StringIO(r.text)):
        pid = x["p"].rsplit("/", 1)[-1]
        sorte = x["type"].rsplit("#", 1)[-1]
        types[sorte] += 1
        lignes.append(f"{pid}\t{sorte}\t{x['label'].replace(chr(9), ' ')}\n")
    (extrait / "proprietes.tsv").write_text("".join(sorted(lignes, key=lambda l: int(l.split("\t")[0][1:]))), encoding="utf-8")
    return dict(types)


def lire_proprietes(extrait: Path = EXTRAIT) -> dict[int, tuple[str, str]]:
    """`proprietes.tsv` → {numéro : (type, libellé)}. Exemple : {19: ("WikibaseItem", "place of birth"), …}."""
    sortie = {}
    with open(extrait / "proprietes.tsv", encoding="utf-8") as f:
        for ligne in f:
            pid, sorte, libelle = ligne.rstrip("\n").split("\t")
            sortie[int(pid[1:])] = (sorte, libelle)
    return sortie


# ---------------------------------------------------------------------------------------------------------------------------------
# Le dump en flux

ECHAPPEMENT_NT = re.compile(r"\\(u[0-9A-Fa-f]{4}|U[0-9A-Fa-f]{8}|.)")


def chaine_nt(brut: bytes) -> str:
    """Une chaîne N-Triples (entre guillemets, sans eux) → le texte. Le dump écrit tout caractère non ASCII en \\uXXXX.

    Exemple : b"K\\u00F6nigreich Belgien" → « Königreich Belgien » ; b'say \\"hi\\"' → 'say "hi"'.
    """
    texte = brut.decode("utf-8", "replace")
    if "\\" not in texte:
        return texte

    def un(m: re.Match) -> str:
        x = m.group(1)
        if x[0] in "uU" and len(x) > 1:
            return chr(int(x[1:], 16))
        return {"n": "\n", "t": "\t", "r": "\r"}.get(x, x)

    texte = ECHAPPEMENT_NT.sub(un, texte)
    # deux \u d'une paire de substitution (UTF-16) → un seul caractère
    return texte.encode("utf-16", "surrogatepass").decode("utf-16", "replace") if any(0xD800 <= ord(c) <= 0xDFFF for c in texte) else texte


def lire_morceau(lignes: bytes, garde_sujet, sorte_de_propriete: dict[int, str]) -> tuple[list[str], list[str], Counter]:
    """Un morceau du dump (des lignes N-Triples entières) → (faits, noms, comptes).

    Exemple : la ligne `<…/Q23> <…/prop/direct/P569> "1732-02-22T00:00:00Z"^^<…#dateTime> .` (Q23 a un article anglais) →
    le fait « 23\\t569\\tt\\t1732-02-22T00:00:00Z » ; `<…/Q31> rdfs:label "Belgium"@en .` → le nom « 31\\tL\\ten\\tBelgium ».
    `garde_sujet(q)` dit si l'élément q a un article anglais (ses faits sont gardés) ; `sorte_de_propriete` : numéro → sorte
    (e élément, t date, q quantité, s chaîne, m texte dans une langue) pour les seules propriétés gardées.
    """
    faits: list[str] = []
    noms: list[str] = []
    comptes: Counter = Counter()
    for ligne in lignes.split(b"\n"):
        if not ligne.startswith(ENTITE):
            continue
        fin_sujet = ligne.find(b">", 32)
        sujet = ligne[32:fin_sujet]
        if not sujet or sujet[0] != 81:   # « Q »
            continue
        reste = ligne[fin_sujet + 2:]
        if reste.startswith(DIRECT):
            comptes["faits_dump"] += 1
            fin_p = reste.find(b">", 38)
            try:
                pid = int(reste[38:fin_p])
                q = int(sujet[1:])
            except ValueError:
                continue
            sorte = sorte_de_propriete.get(pid)
            if sorte is None or not garde_sujet(q):
                continue
            objet = reste[fin_p + 2:-2] if reste.endswith(b" .") else reste[fin_p + 2:]
            valeur = valeur_objet(objet, sorte)
            if valeur is None:
                comptes["faits_valeur_illisible"] += 1
                continue
            faits.append(f"{q}\t{pid}\t{sorte}\t{valeur}")
            comptes["faits_gardes"] += 1
        elif reste.startswith(LIBELLE) or reste.startswith(ALIAS):
            sorte_nom = "L" if reste.startswith(LIBELLE) else "A"
            debut = len(LIBELLE if sorte_nom == "L" else ALIAS) + 2
            arobase = reste.rfind(b'"@')
            if arobase < debut:
                continue
            langue = reste[arobase + 2:-2] if reste.endswith(b" .") else reste[arobase + 2:]
            if langue not in LANGUES_DES_NOMS:
                continue
            texte = chaine_nt(reste[debut:arobase]).replace("\t", " ").replace("\n", " ")
            noms.append(f"{int(sujet[1:])}\t{sorte_nom}\t{langue.decode()}\t{texte}")
            comptes["noms_" + sorte_nom] += 1
    return faits, noms, comptes


def valeur_objet(objet: bytes, sorte: str) -> str | None:
    """L'objet d'un fait N-Triples → sa valeur écrite pour le fichier des faits, selon la sorte de la propriété ; None si illisible
    (valeur inconnue « somevalue », lien vers autre chose qu'un élément…).

    Exemple : (b"<http://www.wikidata.org/entity/Q270>", "e") → "270" ; (b'"1971-12-22T00:00:00Z"^^<…#dateTime>', "t") →
    "1971-12-22T00:00:00Z" ; (b'"+11825551"^^<…#decimal>', "q") → "+11825551" ; (b'"Royaume de Belgique"@fr', "m") →
    "fr:Royaume de Belgique".
    """
    if sorte == "e":
        if objet.startswith(ENTITE + b"Q") and objet.endswith(b">"):
            return objet[33:-1].decode()
        return None
    if not objet.startswith(b'"'):
        return None
    if sorte == "t" and objet.endswith(DATE_XSD):
        return objet[1:-len(DATE_XSD) - 1].decode()
    if sorte == "q" and objet.endswith(DECIMAL_XSD):
        return objet[1:-len(DECIMAL_XSD) - 1].decode()
    if sorte == "m":
        arobase = objet.rfind(b'"@')
        if arobase <= 0:
            return None
        return objet[arobase + 2:].decode() + ":" + chaine_nt(objet[1:arobase]).replace("\t", " ").replace("\n", " ")
    if sorte == "s" and objet.endswith(b'"'):
        return chaine_nt(objet[1:-1]).replace("\t", " ").replace("\n", " ")
    return None


_CONTEXTE: dict = {}
CASES = 48                   # cases de mémoire partagée de TAILLE_MORCEAU (+ marge) : 3 Go en vol au plus


def _garde(q: int) -> bool:
    gardes = _CONTEXTE["gardes"]
    return q < len(gardes) and bool(gardes[q])


def ecrire_morceau(dossier: Path, numero: int, faits: list[str], noms: list[str]) -> None:
    """Les deux fichiers d'un morceau, écrits sous un nom provisoire puis renommés : un morceau présent sur le disque est complet."""
    for nom, contenu in (("faits", faits), ("libelles", noms)):
        chemin = dossier / f"{nom}-{numero:06d}.tsv.gz"
        provisoire = chemin.with_suffix(".tmp")
        with gzip.open(provisoire, "wt", encoding="utf-8", compresslevel=3) as f:
            if contenu:
                f.write("\n".join(contenu) + "\n")
        provisoire.replace(chemin)


def _travail_case(args: tuple[int, int, int]) -> tuple[int, int, dict]:
    """Un ouvrier : le morceau `numero` posé dans la case `case` de la mémoire partagée (`longueur` octets) → ses deux fichiers ; rend la
    case pour qu'elle soit réutilisée."""
    numero, case, longueur = args
    lignes = bytes(_CONTEXTE["cases"][case].buf[:longueur])
    faits, noms, comptes = lire_morceau(lignes, _garde, _CONTEXTE["sortes"])
    ecrire_morceau(_CONTEXTE["dossier"], numero, faits, noms)
    comptes["octets"] = longueur
    return numero, case, dict(comptes)


def morceaux_du_flux(flux, taille: int = TAILLE_MORCEAU):
    """Coupe un flux d'octets en morceaux d'environ `taille` octets, chacun fini à une fin de ligne ; rend (numéro, octets).
    Le découpage ne dépend que du flux et de `taille` : deux passes donnent les mêmes morceaux (c'est ce qui permet la reprise).
    Exemple : b"a\\nbb\\ncc\\n" lu par 4 octets → (0, b"a\\n"), (1, b"bb\\ncc\\n")."""
    reste = b""
    numero = 0
    while True:
        bloc = flux.read(taille)
        if not bloc:
            break
        bloc = reste + bloc
        coupe = bloc.rfind(b"\n")
        if coupe < 0:
            reste = bloc
            continue
        yield numero, bloc[:coupe + 1]
        numero += 1
        reste = bloc[coupe + 1:]
    if reste:
        yield numero, reste


def remplir_case(flux, tampon, reste: bytes, taille: int = TAILLE_MORCEAU) -> tuple[int, bytes, bool]:
    """Pose dans `tampon` (une case de mémoire partagée) la fin du morceau précédent puis `taille` octets du flux, et coupe à la dernière
    fin de ligne ; rend (longueur utile, nouveau reste, flux fini ?). Le découpage est celui de `morceaux_du_flux` (mêmes morceaux).
    Exemple : flux b"a\\nbb\\ncc\\n", taille 4, reste b"" → (2, b"bb", faux) : la case tient b"a\\n"."""
    tampon[:len(reste)] = reste
    lu = flux.readinto(tampon[len(reste):len(reste) + taille])
    total = len(reste) + lu
    if lu == 0:
        return total, b"", True
    debut_recherche = max(0, total - (4 << 20))
    coupe = bytes(tampon[debut_recherche:total]).rfind(b"\n")
    if coupe < 0:
        raise ValueError("une ligne de plus de 4 Mio dans le dump")
    coupe += debut_recherche
    return coupe + 1, bytes(tampon[coupe + 1:total]), False


def extraire_dump(dump: Path = DUMP, extrait: Path = EXTRAIT, processus: int = 40, fils_bz2: int = 24,
                  limite_morceaux: int | None = None) -> dict:
    """La passe sur le dump (voir l'en-tête). Rend les comptes ; écrit `extrait/dump/…` et `extrait/dump.stats.json`.

    Exemple : `extraire_dump(processus=40)` → ~12 000 morceaux, chacun ses faits et ses noms ; relancée après une coupure, elle ne
    recalcule que les morceaux absents (la décompression, elle, repasse sur tout le flux : ~15 min).
    Ce qu'elle fait : les éléments qui ont un article anglais (`enwiki_q.tsv`) deviennent un tableau d'octets indexé par Q, hérité
    par les ouvriers (fork) ; les propriétés gardées (`proprietes.tsv`, `TYPES_GARDES`) ; le flux décompressé (indexed_bzip2,
    `fils_bz2` fils, ~1 Go/s) est versé directement dans `CASES` cases de mémoire partagée (`remplir_case` : aucune copie par les tuyaux
    du bassin — la première version les envoyait en octets et plafonnait à 150 Mo/s) ; un ouvrier reçoit (numéro, case, longueur),
    traite le morceau et rend la case.
    """
    import queue
    from multiprocessing import shared_memory

    import indexed_bzip2
    import numpy as np

    debut = time.time()
    sortie = extrait / "dump"
    sortie.mkdir(parents=True, exist_ok=True)
    qs = [int(l.split("\t", 1)[0]) for l in open(extrait / "enwiki_q.tsv", encoding="utf-8")]
    gardes = np.zeros(max(qs) + 1, dtype=np.uint8)
    gardes[np.array(qs)] = 1
    cases = [shared_memory.SharedMemory(create=True, size=TAILLE_MORCEAU + (8 << 20)) for _ in range(CASES)]
    _CONTEXTE.update({"gardes": gardes, "dossier": sortie, "cases": cases,
                      "sortes": {p: TYPES_GARDES[s] for p, (s, _) in lire_proprietes(extrait).items() if s in TYPES_GARDES}})
    faits_ok = {int(p.name[6:12]) for p in sortie.glob("faits-*.tsv.gz")}
    noms_ok = {int(p.name[9:15]) for p in sortie.glob("libelles-*.tsv.gz")}
    deja = faits_ok & noms_ok
    comptes: Counter = Counter()
    libres: queue.Queue = queue.Queue()
    for i in range(CASES):
        libres.put(i)
    journal = open(extrait / "dump.journal", "a", encoding="utf-8")
    try:
        with multiprocessing.get_context("fork").Pool(processus) as pool, \
                indexed_bzip2.open(str(dump), parallelization=fils_bz2) as flux:
            reste, numero, fini = b"", 0, False

            def recevoir(resultat) -> None:
                _, case, c = resultat
                comptes.update(c)
                comptes["morceaux_faits"] += 1
                libres.put(case)

            erreurs: list = []
            while not fini and (limite_morceaux is None or numero < limite_morceaux):
                case = libres.get()
                longueur, reste, fini = remplir_case(flux, cases[case].buf, reste)
                if longueur == 0:
                    libres.put(case)
                    break
                if numero in deja:
                    comptes["morceaux_sautes"] += 1
                    libres.put(case)
                else:
                    pool.apply_async(_travail_case, ((numero, case, longueur),), callback=recevoir, error_callback=erreurs.append)
                numero += 1
                if numero % 100 == 0:
                    ecoule = time.time() - debut
                    journal.write(f"{time.strftime('%H:%M:%S')} morceau {numero} ; {comptes['octets'] / 1e9:,.1f} Go traités en "
                                  f"{ecoule:,.0f} s ({comptes['octets'] / 1e6 / max(ecoule, 1):,.0f} Mo/s) ; faits gardés "
                                  f"{comptes['faits_gardes']:,} ; noms {comptes['noms_L'] + comptes['noms_A']:,}\n")
                    journal.flush()
                if erreurs:
                    raise erreurs[0]
            pool.close()
            pool.join()
            if erreurs:
                raise erreurs[0]
    finally:
        for c in cases:
            c.close()
            c.unlink()
    stats = dict(comptes) | {"morceaux": numero, "duree_s": round(time.time() - debut, 1), "complet": limite_morceaux is None}
    (extrait / "dump.stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=1), encoding="utf-8")
    journal.write(f"{time.strftime('%H:%M:%S')} fini : {json.dumps(stats, ensure_ascii=False)}\n")
    journal.close()
    return stats


# ---------------------------------------------------------------------------------------------------------------------------------
# La base SQLite

# les propriétés de service de Wikimedia (catégories, modèles, portails, doublons, sources qui décrivent l'élément) : leur objet n'est
# jamais ce qu'une phrase dit du sujet ; écartées par leur libellé anglais
PROPRIETES_DE_SERVICE = re.compile(r"categor|template|wikimedia|commons|portal|wikiproject|duplicat|described by source|focus list|"
                                   r"maintained by|topic's main|main topic|is a list of|has list|outline|route diagram|unicode|gallery|"
                                   r"wikidata|wikipedia|wiki\b|property|lexeme|item for this sense|sandbox|pronunciation audio",
                                   re.IGNORECASE)
P_GENTILE = 1549          # demonym : « Polish » pour la Pologne, une écriture du pays dans une phrase


def proprietes_gardees(proprietes: dict[int, tuple[str, str]]) -> dict[int, str]:
    """Les propriétés qu'une phrase peut écrire : un type gardé (`TYPES_GARDES`) et pas une propriété de service.
    Exemple : P19 (place of birth, élément) → « e » ; P910 (topic's main category) → écartée ; P214 (VIAF ID) → écartée."""
    return {p: TYPES_GARDES[s] for p, (s, l) in proprietes.items() if s in TYPES_GARDES and not PROPRIETES_DE_SERVICE.search(l)}


def construire_base(extrait: Path = EXTRAIT, base: Path = BASE) -> dict:
    """Les morceaux du dump → `wikidata_enwiki.sqlite` (voir l'en-tête) ; rend les comptes.

    Exemple : la base répond à « SELECT pid, sorte, valeur FROM fait WHERE q = 8061542 » → (19, 'e', '270'), (569, 't',
    '1971-12-22T00:00:00Z'), … et à « SELECT forme, sorte FROM nom WHERE q = 270 » → ('Warsaw', 'L'), ('Warszawa', 'A'), ('Warsaw', 'T').
    Ce qu'elle fait : (1) les faits des propriétés gardées, et l'ensemble des éléments utiles (sujets et objets) ; (2) les noms des
    seuls éléments utiles ; (3) les titres actuels (sorte T) et les gentilés anglais (P1549, sorte D) ; (4) `titre_unique` : un titre
    d'article qui n'est le nom (libellé, alias, titre) d'aucun autre élément à article et n'est pas une page d'homonymie — le seul cas
    où un nom écrit, hors des faits du sujet, désigne une entité sans ambiguïté ; (5) les index.
    """
    import numpy as np

    debut = time.time()
    provisoire = base.with_suffix(".tmp")
    if provisoire.exists():
        provisoire.unlink()
    db = sqlite3.connect(provisoire)
    db.executescript("PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF; PRAGMA cache_size=-2000000;"
                     "CREATE TABLE propriete (pid INTEGER PRIMARY KEY, type TEXT, libelle TEXT);"
                     "CREATE TABLE entite (q INTEGER PRIMARY KEY, titre TEXT, homonymie INTEGER);"
                     "CREATE TABLE fait (q INTEGER, pid INTEGER, sorte TEXT, valeur TEXT);"
                     "CREATE TABLE nom (q INTEGER, forme TEXT, sorte TEXT);"
                     "CREATE TABLE titre_unique (forme TEXT PRIMARY KEY, q INTEGER) WITHOUT ROWID;")
    proprietes = lire_proprietes(extrait)
    gardees = proprietes_gardees(proprietes)
    db.executemany("INSERT INTO propriete VALUES (?, ?, ?)", [(p, s, l) for p, (s, l) in proprietes.items()])
    titres: dict[int, tuple[str, int]] = {}
    for ligne in open(extrait / "enwiki_q.tsv", encoding="utf-8"):
        q, titre, homonymie = ligne.rstrip("\n").split("\t")
        titres[int(q)] = (titre, int(homonymie))
    db.executemany("INSERT INTO entite VALUES (?, ?, ?)", ((q, t, h) for q, (t, h) in titres.items()))
    comptes: Counter = Counter()
    utiles = np.zeros(200_000_000, dtype=np.uint8)
    utiles[np.fromiter(titres.keys(), dtype=np.int64)] = 1
    par_propriete: Counter = Counter()
    for chemin in sorted((extrait / "dump").glob("faits-*.tsv.gz")):
        lignes = []
        with gzip.open(chemin, "rt", encoding="utf-8") as f:
            for ligne in f:
                q, pid, sorte, valeur = ligne.rstrip("\n").split("\t", 3)
                pid = int(pid)
                if pid not in gardees:
                    continue
                lignes.append((int(q), pid, sorte, valeur))
                par_propriete[pid] += 1
                if sorte == "e":
                    o = int(valeur)
                    if o < len(utiles):
                        utiles[o] = 1
        db.executemany("INSERT INTO fait VALUES (?, ?, ?, ?)", lignes)
        comptes["faits"] += len(lignes)
    for chemin in sorted((extrait / "dump").glob("libelles-*.tsv.gz")):
        lignes = []
        with gzip.open(chemin, "rt", encoding="utf-8") as f:
            for ligne in f:
                q, sorte, _, forme = ligne.rstrip("\n").split("\t", 3)
                q = int(q)
                if q < len(utiles) and utiles[q]:
                    lignes.append((q, forme, sorte))
                comptes["noms_lus"] += 1
        db.executemany("INSERT INTO nom VALUES (?, ?, ?)", lignes)
        comptes["noms_gardes"] += len(lignes)
    db.executemany("INSERT INTO nom VALUES (?, ?, 'T')", ((q, t) for q, (t, _) in titres.items()))
    db.execute("INSERT INTO nom SELECT q, substr(valeur, instr(valeur, ':') + 1), 'D' FROM fait "
               f"WHERE pid = {P_GENTILE} AND (valeur LIKE 'en:%' OR valeur LIKE 'mul:%')")
    db.commit()
    db.execute("CREATE INDEX fait_q ON fait (q)")
    db.execute("CREATE INDEX nom_q ON nom (q)")
    db.execute("CREATE INDEX nom_forme ON nom (forme)")
    # (4) les titres uniques : la forme est le titre de q, et aucun autre élément à article n'a ce nom
    db.execute("INSERT INTO titre_unique SELECT n.forme, n.q FROM nom n JOIN entite e ON e.q = n.q WHERE n.sorte = 'T' AND e.homonymie = 0 "
               "AND NOT EXISTS (SELECT 1 FROM nom m JOIN entite e2 ON e2.q = m.q WHERE m.forme = n.forme AND m.q != n.q)")
    db.commit()
    comptes["titres_uniques"] = db.execute("SELECT COUNT(*) FROM titre_unique").fetchone()[0]
    comptes["entites_enwiki"] = len(titres)
    comptes["elements_utiles"] = int(utiles.sum())
    comptes["proprietes_gardees"] = len(gardees)
    comptes["proprietes_avec_faits"] = len(par_propriete)
    db.close()
    provisoire.replace(base)
    stats = dict(comptes) | {"faits_par_propriete": {f"P{p} {proprietes[p][1]}": n for p, n in par_propriete.most_common()},
                             "duree_s": round(time.time() - debut, 1)}
    (extrait / "base.stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=1), encoding="utf-8")
    return stats


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("etape", choices=["titres", "proprietes", "dump", "base"])
    p.add_argument("--processus", type=int, default=40)
    p.add_argument("--fils-bz2", type=int, default=24)
    p.add_argument("--morceaux-max", type=int, default=None, help="s'arrêter après N morceaux (essai)")
    a = p.parse_args(argv)
    if a.etape == "titres":
        stats = construire_titres()
    elif a.etape == "proprietes":
        stats = telecharger_proprietes()
    elif a.etape == "dump":
        stats = extraire_dump(processus=a.processus, fils_bz2=a.fils_bz2, limite_morceaux=a.morceaux_max)
    else:
        stats = construire_base()
    print(json.dumps({k: v for k, v in stats.items() if k != "faits_par_propriete"}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
