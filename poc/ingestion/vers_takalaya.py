#!/usr/bin/env python3
"""Phase 3 — ingérer un corpus dans takalaya.

    .venv/bin/python poc/ingestion/vers_takalaya.py --source simple
    .venv/bin/python poc/ingestion/vers_takalaya.py --source simple --limite 5000   # un essai court

À quoi ça sert : remplir la base takalaya avec ce que l'extracteur du POC (`cortex/extraction.py`) tire de chaque phrase, pour
pouvoir ensuite mesurer la couverture (phase 4) et répondre à des questions (phase 5). C'est aussi la bascule du POC
(takalaya, roadmap 10 pas 4) : le stockage `graphe.npz` est remplacé par un fichier `.rkyv`.

Trois temps, chacun repris là où il s'est arrêté :
1. **exporter** : le parquet de Wikipédia (téléchargé par `jeux/telecharger.py`) devient un fichier texte, un article par ligne,
   balisage retiré (`cortex/corpus.py`), et un fichier de titres à côté, dans le même ordre ;
2. **analyser** : spaCy, en parallèle, par parts (`cortex/parallele.py`) — l'étape longue, jamais refaite ;
3. **ingérer** : une passe compte les groupes nominaux récurrents (« united states », « new york ») ; une seconde passe relit
   chaque document analysé, fusionne ces groupes en un seul mot, extrait les triplets `(mot, rôle, gouverneur)`, et écrit :
   - pour un gouverneur **verbe** : un **événement** `verbe{rôle: mot, …}` par `event` (hash-consé : la même phrase lue deux
     fois compte 2), avec la partie `polarité: non` si le verbe est nié ; la projection de takalaya écrit `mot →rôle→ verbe`
     dans le profil ;
   - pour un autre gouverneur (nom, adjectif) : un lien de profil `accumulate(mot, rôle, gouverneur, 1)` ;
   - le document d'origine comme **provenance** de chaque événement (le titre est une notion de la langue « doc ») ;
   - avant tout : les suites de noms propres deviennent une notion (« xawery żuławski »), et « he / she / it » renvoie au titre
     de l'article (`ingestion/entites.py`).

Exemple : « The United States Army built the dam. » donne, si « united states army » est un groupe connu,
`build{agent: united states army, patient: dam}` ; « Cats do not eat vegetables. » donne `eat{agent: cat, patient: vegetable,
polarité: non}` ; « The black cat » donne `black →attribut→ cat` dans le profil.

Ce qu'on mesure à la fin (le « fini quand » de la phase 3) : le temps d'ingestion, le nombre de composés, la taille du fichier.
Ils sont écrits dans `<sortie>.rapport.json`, avec un échantillon lisible dans `<sortie>.txt`.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Iterable, Iterator

RACINE_POC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE_POC))  # pour `cortex` et `jeux`, lancé d'où qu'on veuille

from cortex import analyse, parallele  # noqa: E402
from cortex.comptage import NOMS_A_CHIFFRES, correction_active, declarer_noms_a_chiffres, forme_utile  # noqa: E402
from cortex.corpus import nettoyer_balisage  # noqa: E402
from cortex.extraction import Mot, fusionner_groupes, groupes, index_groupes, triplets  # noqa: E402
from cortex.transition_v3 import ecrit_par_lots, ecrit_par_lots_nommes, preparer_la_prose  # noqa: E402
from ingestion.dates import ROLE_TEMPS, detecter_dates, est_date, liens_de_la_parenthese, regles_dates, valeur_de_date  # noqa: E402
from ingestion.entites import (CLES_PARTAGEES, cle_du_sujet, declarer_cles_partagees, prenoms_du_titre,  # noqa: E402
                               fusionner_groupes_contigus, fusionner_noms_au_de, fusionner_noms_propres, fusionner_titre, forme_du_titre,
                               propager_sujet_relatives, ramener_pronoms, ramener_sujet_au_titre)

ROLE_ALIAS = "alias"   # « charles saunders →alias→ charles joel saunders » : le nom long du sujet de l'article (entites.ramener_sujet_au_titre)

DONNEES = RACINE_POC / "data"
FAMILLES = dict(structure=0, stats=1, nature=2, derived=3)   # le choix de Cortex, une fois pour toutes (D58)
LANGUE_TEXTES = "en"
LANGUE_DOCUMENTS = "doc"                                        # les titres d'articles : une langue à part (D55)
PARTIES_MAX = 8                                                 # au-delà, un événement n'est plus une phrase mais une liste
# La mesure témoin d'une correction de l'ingestion (26 octobre 2026) : `CORTEX_SANS_CORRECTION=chiffres,decoupe vers_takalaya.py …` ingère
# sans elles, dans le même état de l'arbre (`comptage.correction_active`). Les noms :
CORRECTIONS = {
    "chiffres": "comptage.est_nom_a_chiffres : un titre d'article ou un nom à ordinal (« 45 fathers ») est une notion",
    "decoupe": "decouper_parties : un événement de plus de PARTIES_MAX parties est découpé, pas tronqué",
    "nommant": "dates.parenthese_du_sujet : après « better known as », les noms propres ne sont pas des lieux",
    "annees": "dates : les années sous 1000 (« 3 August 979 », « Josephus (37 – 100) »)",
    "colles": "dates.reparer_nombres_colles : « 1926- », « 1916may », « 1914–2001 », « 110210 » redeviennent des mots séparés",
    "marques": "dates.parenthese_du_sujet : « (d. 20 March 851) » est une mort, « (b. …) » une naissance",
    "titres": "entites.fusionner_titre compare sans ponctuation (« Diagnosis: Death », « Strangers' Meeting ») ; « (Otto) » garde sa forme",
    "titre_approche": "entites._titre_approche_en_tete : « For Love of an Enemy is … » sous le titre « For the Love of an Enemy »",
    "sujet_copule": "entites._sujet_de_la_copule_au_titre : « Adieu Bonaparte or … (translit. Weda'an Bonapart) is » : le sujet est le titre",
    "lieux_communs": "lieu_plausible : `die{lieu: age}` devient `die{circonstance: age}` (born / die / bury)",
    "alias_sortie": "entites.alias_de_la_premiere_phrase : « (released in the US as Lulu the Tool) » → alias du titre",
    "lieu_avant_date": "dates.parenthese_du_sujet, lieux : « (Latacunga, 1903 – Caracas, 2002) » : le lieu devant la naissance, l'autre à la mort",
    "reste_du_nom": "entites.ramener_sujet_au_titre : « Abner Benaim (Panamá, 1971) » : le lieu collé au nom redevient un mot",
    "ce_film": "entites.ramener_type : « This film was … directed by Giuseppe Vari » → le titre",
    "partition": "entites.ramener_type : « The original music score was composed by Michel Colombier » → le titre (article d'œuvre)",
    "pays_lieu": "lieux._pays_par_la_premiere_phrase : « Pleshkovo is a rural locality … Altai Krai, Russia » → pays",
    "cause_mort": "die{possession | origine: X} → die{cause: X} (« died of a heart attack »)",
    "cle_article": "entites.cle_du_sujet : l'article dont la forme courte est partagée a pour nœud son titre complet, « fame (1936 film) »",
    "cle_precise": "operations_a_la_cle : la forme courte partagée et la clé sont reliées par precise / generalise, plus par alias (deux entités)",
    "voisinage_parente": "regles/voisinage : un père / une mère lu qui est le parent d'un autre (« Laurette, daughter of X ») ou accolé à une autre parenté n'est pas écrit",
    "voisinage_realisateur": "regles/voisinage : un réalisateur lu qui suit une autre fonction (« starring X », « produced by X ») n'est pas écrit",
    "voisinage_lieu": "regles/voisinage : un lieu de mort lu dans un paragraphe dont aucune phrase qui le nomme ne parle de mort n'est pas écrit",
    "voisinage_sexe": "regles/voisinage : le sexe d'un parent par les mots autour (« A and her second husband B » : A est la mère)",
    "lieu_englobant": "regles/lieux : « born in A, B in C » — un seul lieu de naissance (A), les autres en englobants `dans`",
    "mort_donnee": "lieux._mort_donnee_ou_accidentelle : « was executed … in Pest », « died in a plane crash near Monterrey » → lieu_mort",
    "mere_par": "parente._parents_par_qui : « daughter of Philip II by Audata », « and his queen, Gaudiosa » → mere",
    "carriere": "regles/carriere.py : « professor at X » → work, « a B.A. from X » → study, « the recipient of D » → receive",
    "cause_deces": "regles/deces.py : « dying of pneumonia », « died after a short illness » → die{cause}",
    "annees_designation": "dates.annees_anciennes_apres_le_sujet : « Oda of Metz (ca. 910 – …) » saute « of Metz » ; « (899 – August 15, 932) »",
    "annees_mort": "dates.annees_anciennes_de_la_mort : « (died 834) », « (d. c. 998) », « killed in 802 » → une année",
    "autres_noms": "autres_noms.py : le nom qui ouvre la première phrase, « born X », « also known as X » → alias de la clé de l'article",
    "attributs_coordonnes": "extraction.sujets_des_attributs_coordonnes : « was a Polish comedian, singer and actor » → identite vers les trois",
    "liste_en_nmod": "extraction.sujets_des_attributs_coordonnes : « a composer, pianist, violinist and music teacher » lu composer nmod teacher",
    "metier_sans_gentile": "lieux.metier_sans_gentile : `identite` vers « lawyer », plus « american lawyer » (la nationalité est écrite à part)",
    "identite_non_attribut": "extraction._attribut_de_sorte : « was married », « a member of X », « the son of Y » → qualite, plus identite",
    "prenom_du_titre": "entites.ramener_prenom (hors défaut : CORTEX_COREF=type,famille,prenom) : « Gerhard died … » dans « Gerhard VI of Jülich » → le titre",
    "mort_la_meme": "lieux._lieu_du_meme_endroit : « born in Houston and died there », « born in Mitau, where he also died », « died in a tournament in X »",
    "carriere_plus": "carriere._carriere_plus : « appointed a Member of the Order of Canada », « an inductee of », « matriculated at », « his education at », « a student at »",
    "parenthese_brute": "lieux_par_la_parenthese_brute : « (– Saronno, 29 September 1355) » — le lieu après le tiret du texte brut est la mort",
    "mere_apres_titre": "parente._absorber : « son of X, 10th Duke of Leeds and Lady Katherine Lambton » — la personne coordonnée au titre du père",
    "mere_par_mariage": "parente : « daughter of Henry III from his second marriage with Agnes », « and his empress Sophia », « Her parents were A and B »",
    "publication_oeuvre": "dates : « a Portuguese film comedy from 1943 », « a film which was released … on 26 November 1999 » → la date de l'œuvre",
    "parente_apposee": "parente._parente_apposee : « a grandson of Genghis Khan, the fifth son of Jochi » — le fils est le sujet, pas Genghis Khan",
    "noms_au_de": "entites.fusionner_noms_au_de : « University of Bergen », « Order of the British Empire », « St John's College » restent un nom",
    "gentile_qualifiant": "lieux.GENTILES_QUI_QUALIFIENT : « American football player », « French horn player » : pas de nationalité, gentilé gardé",
}

SOURCES = {
    "simple": {"parquet": DONNEES / "jeux" / "wikipedia-simple" / "20231101.simple", "seuil_groupe": 20},
    "wikipedia": {"parquet": DONNEES / "jeux" / "wikipedia-en" / "20231101.en", "seuil_groupe": 200},
    # Les paragraphes fournis avec les questions de 2Wiki (dev) : le corpus qui contient, par construction, les faits demandés.
    # Il sert à mesurer l'EXTRACTEUR seul (phase 4), indépendamment de ce que Wikipédia simplifié couvre.
    "2wiki-contextes": {"json": DONNEES / "jeux" / "2wiki" / "dev.json", "seuil_groupe": 3},
    # Tous les paragraphes de contexte de 2Wiki, dev PUIS train (dédoublonnés par titre) : dix fois plus de démonstrations pour le
    # marcheur ; dev en premier, pour que `--parts-max` sur les premières parts redonne la base du dev.
    "2wiki-tout": {"json": [DONNEES / "jeux" / "2wiki" / "dev.json", DONNEES / "jeux" / "2wiki" / "train.json"], "seuil_groupe": 3},
    # Les paragraphes du dev de MuSiQue (21 100 paragraphes distincts par (titre, texte), 17 629 titres) : des paragraphes que les lecteurs
    # appris n'ont jamais vus, pour mesurer l'ingestion HORS de 2Wiki (`mesures/banc_musique.py`, PLAN §8.9).
    "musique-dev": {"jsonl_musique": DONNEES / "jeux" / "musique" / "musique_ans_v1.0_dev.jsonl", "seuil_groupe": 3},
    # 20 000 articles entiers de Wikipédia anglais tirés dans le partage test du jeu V2 (PLAN §8.12) : le corpus est écrit d'avance par
    # `jeux/wikidata_source_test.py` (data/corpus/wikidata-test.txt et .titres.txt), il n'y a rien à exporter ; le banc est
    # `mesures/banc_wikidata.py`, sur les faits Wikidata alignés de ces articles.
    "wikidata-test": {"corpus_ecrit_par": "jeux/wikidata_source_test.py", "seuil_groupe": 3},
}


# ─────────────────────────────── 1. exporter ───────────────────────────────

def exporter_corpus(dossier_parquet: Path, corpus_texte: Path, titres: Path, limite: int | None = None) -> int:
    """Le parquet devient un texte, un article par ligne ; les titres à côté, une ligne chacun, dans le même ordre.

    Exemple : `exporter_corpus(…/20231101.simple, data/corpus/simple.txt, data/corpus/simple.titres.txt)` écrit 241 787 lignes
    dans chaque fichier ; la ligne 1 du corpus est le texte d'« April », la ligne 1 des titres est « April ».
    Ce qu'elle fait : lit chaque fichier parquet par lots de 2 000 lignes (jamais tout en mémoire), retire le balisage, remplace
    les sauts de ligne par des espaces (un article = une ligne), écrit dans des fichiers provisoires renommés à la fin (atomique :
    un fichier présent est complet). Rend le nombre d'articles.
    """
    import pyarrow.parquet as pq

    corpus_texte.parent.mkdir(parents=True, exist_ok=True)
    provisoire_c, provisoire_t = corpus_texte.with_suffix(".partiel"), titres.with_suffix(".partiel")
    n = 0
    with open(provisoire_c, "w", encoding="utf-8") as fc, open(provisoire_t, "w", encoding="utf-8") as ft:
        for fichier in sorted(dossier_parquet.glob("*.parquet")):
            for lot in pq.ParquetFile(fichier).iter_batches(batch_size=2000, columns=["title", "text"]):
                for titre, texte in zip(lot.column("title").to_pylist(), lot.column("text").to_pylist()):
                    if limite is not None and n >= limite:
                        break
                    fc.write(nettoyer_balisage(texte or "").replace("\n", " ").replace("\r", " ") + "\n")
                    ft.write((titre or "").replace("\n", " ") + "\n")
                    n += 1
                if limite is not None and n >= limite:
                    break
            if limite is not None and n >= limite:
                break
    provisoire_c.replace(corpus_texte)
    provisoire_t.replace(titres)
    return n


def exporter_contextes_2wiki(fichier_json: Path | list[Path], corpus_texte: Path, titres: Path, limite: int | None = None) -> int:
    """Les paragraphes de contexte des questions de 2Wiki deviennent un corpus : un paragraphe par ligne, son titre à côté.

    Exemple : la question « Who is the mother of the director of film Polish-Russian War (Film)? » apporte dix paragraphes, dont
    « Xawery Żuławski (born 22 December 1971 in Warsaw) is a Polish film director. … He is the son of actress Małgorzata Braunek
    and director Andrzej Żuławski. », sous le titre « Xawery Żuławski ».
    Ce qu'elle fait : parcourt les questions, chaque paragraphe de `context` (un titre, une liste de phrases) ; un même titre n'est
    écrit qu'une fois (les paragraphes se répètent d'une question à l'autre) ; écriture atomique comme `exporter_corpus`.
    Plusieurs fichiers (`2wiki-tout` : dev puis train) sont lus dans l'ordre donné, un à la fois (train.json fait 708 Mo), avec un
    seul ensemble de titres vus : un titre du train déjà dans le dev n'est pas réécrit.
    """
    corpus_texte.parent.mkdir(parents=True, exist_ok=True)
    provisoire_c, provisoire_t = corpus_texte.with_suffix(".partiel"), titres.with_suffix(".partiel")
    fichiers = list(fichier_json) if isinstance(fichier_json, (list, tuple)) else [fichier_json]
    vus: set[str] = set()
    n = 0
    with open(provisoire_c, "w", encoding="utf-8") as fc, open(provisoire_t, "w", encoding="utf-8") as ft:
        for fichier in fichiers:
            with open(fichier, encoding="utf-8") as f:
                questions = json.load(f)
            for q in questions:
                for titre, phrases in q.get("context", []):
                    if titre in vus:
                        continue
                    vus.add(titre)
                    fc.write(" ".join(phrases).replace("\n", " ").replace("\r", " ") + "\n")
                    ft.write(titre.replace("\n", " ") + "\n")
                    n += 1
                    if limite is not None and n >= limite:
                        break
                if limite is not None and n >= limite:
                    break
            del questions
            if limite is not None and n >= limite:
                break
    provisoire_c.replace(corpus_texte)
    provisoire_t.replace(titres)
    return n


def exporter_paragraphes_musique(fichier_jsonl: Path, corpus_texte: Path, titres: Path, limite: int | None = None) -> int:
    """Les paragraphes des questions de MuSiQue deviennent un corpus : un paragraphe par ligne, son titre à côté, dans le même ordre.

    À quoi ça sert : mesurer l'ingestion sur des paragraphes que les lecteurs appris (entraînés sur 2Wiki) n'ont jamais vus.
    Exemple : la première question du dev apporte vingt paragraphes, dont « Grant's First Stand is the debut album by American jazz guitarist
    Grant Green … » sous le titre « Grant's First Stand ».
    Ce qu'elle fait : lit le fichier ligne par ligne (une question par ligne), écrit chaque paragraphe (`title`, `paragraph_text`) une seule
    fois par couple (titre, texte) — un même titre peut revenir avec un autre texte (un autre paragraphe du même article : 1 090 titres du dev
    sont dans ce cas, jusqu'à 42 paragraphes) et il est alors écrit une fois par texte ; écriture atomique comme `exporter_corpus`.
    """
    corpus_texte.parent.mkdir(parents=True, exist_ok=True)
    provisoire_c, provisoire_t = corpus_texte.with_suffix(".partiel"), titres.with_suffix(".partiel")
    vus: set[tuple[str, str]] = set()
    n = 0
    with open(fichier_jsonl, encoding="utf-8") as f, open(provisoire_c, "w", encoding="utf-8") as fc, \
            open(provisoire_t, "w", encoding="utf-8") as ft:
        for ligne in f:
            if not ligne.strip():
                continue
            for paragraphe in json.loads(ligne).get("paragraphs", []):
                titre, texte = paragraphe.get("title", ""), paragraphe.get("paragraph_text", "")
                if (titre, texte) in vus:
                    continue
                vus.add((titre, texte))
                fc.write(texte.replace("\n", " ").replace("\r", " ") + "\n")
                ft.write(titre.replace("\n", " ") + "\n")
                n += 1
                if limite is not None and n >= limite:
                    break
            if limite is not None and n >= limite:
                break
    provisoire_c.replace(corpus_texte)
    provisoire_t.replace(titres)
    return n


# ─────────────────────────────── 3. ingérer ────────────────────────────────

def parts_a_lire(dossier_parts: Path, parts_max: int | None = None, parts_debut: int = 0) -> list[Path]:
    """Les parts d'analyse à ingérer, dans l'ordre du corpus : toutes, ou `parts_max` parts à partir de la `parts_debut`-ième.

    Exemple : `parts_a_lire(data/analyse/wikipedia, 100)` rend `part0000.gz` … `part0099.gz` ; `parts_a_lire(…, 24, 48)` rend
    `part0048.gz` … `part0071.gz` (la troisième base de `wikipedia_par_etapes.py`). Les parts sont des plages d'octets consécutives du
    corpus (`cortex/corpus.fichier`), donc les parts K..K+N−1 sont des documents consécutifs du corpus et leurs titres sont les lignes
    `titres[d_K : d_K + n_K + … + n_{K+N−1}]` du fichier de titres, `d_K` étant le nombre de documents des parts 0..K−1 (`comptes_par_part`).
    """
    parts = parallele.parts_analysees(dossier_parts)[parts_debut:]
    return parts[:parts_max] if parts_max is not None else parts


def documents_analyses(dossier_parts: Path, parts_max: int | None = None, parts_debut: int = 0) -> Iterator[list[Mot]]:
    """Relit les documents analysés, part après part, dans l'ordre du corpus (`parts_max` parts à partir de `parts_debut` si donné)."""
    for part in parts_a_lire(dossier_parts, parts_max, parts_debut):
        yield from analyse.lire_analyse(part)


FICHIER_COMPTES = "comptes.json"   # dans le dossier des parts : le nombre de documents de chaque part, dans l'ordre


def _compter_lignes(part: str) -> int:
    """Le nombre de documents d'une part : ses lignes (un document par ligne), comptées sur les octets décompressés, sans décoder."""
    import gzip
    n = 0
    with gzip.open(part, "rb") as f:
        while True:
            bloc = f.read(1 << 22)
            if not bloc:
                return n
            n += bloc.count(b"\n")


def comptes_par_part(dossier_parts: Path, processus: int = 1) -> list[int]:
    """Le nombre de documents de chaque part, dans l'ordre, mis en cache dans `<dossier>/comptes.json` (calculé une fois, en parallèle).

    À quoi ça sert : `--parts-debut K` doit savoir où commencent les titres des parts K et suivantes — à la ligne d_K = n_0 + … + n_{K−1}
    du fichier de titres — sans relire les K premières parts à chaque base. Exemple : sur Wikipédia anglais (512 parts, 27 Go),
    `comptes_par_part(data/analyse/wikipedia, 16)` rend `[12 491, 12 518, …]` et l'écrit dans `comptes.json` ; l'appel suivant lit le fichier.
    Ce qu'elle fait : si le cache existe avec autant d'entrées que de parts, le rend ; sinon compte les lignes de chaque part gzip dans un
    bassin de `processus` ouvriers (`_compter_lignes`), écrit le cache (fichier provisoire puis renommage) et le rend.
    """
    import multiprocessing as mp
    parts = parallele.parts_analysees(dossier_parts)
    cache = dossier_parts / FICHIER_COMPTES
    if cache.exists():
        comptes = json.loads(cache.read_text(encoding="utf-8"))
        if isinstance(comptes, list) and len(comptes) == len(parts):
            return comptes
    if processus <= 1:
        comptes = [_compter_lignes(str(p)) for p in parts]
    else:
        with mp.Pool(processus) as pool:
            comptes = pool.map(_compter_lignes, [str(p) for p in parts])
    provisoire = cache.with_suffix(".partiel")
    provisoire.write_text(json.dumps(comptes), encoding="utf-8")
    provisoire.replace(cache)
    return comptes


def compter_groupes(documents: Iterable[list[Mot]], seuil: int) -> set[str]:
    """Passe 1 : les groupes nominaux assez récurrents pour devenir une notion (« la grammaire propose, la récurrence dispose »).

    Exemple : avec le seuil 20, « united states » (des milliers d'occurrences) est retenu, « small village » (3) ne l'est pas.
    Ce qu'elle fait : compte chaque groupe candidat de chaque document (`groupes`, toutes longueurs), garde ceux dont la forme
    est utile (`forme_utile` : pas de chiffre, trois caractères au moins) et le compte atteint le seuil.
    """
    compteur: Counter[str] = Counter()
    for mots in documents:
        compteur.update(g.forme() for g in groupes(mots))
    return {forme for forme, n in compteur.items() if n >= seuil and forme_utile(forme)}


# Les règles d'extraction par relation. Une règle est une fonction `(mots, titre) -> (evenements, liens)` où `evenements` est une
# liste de `(verbe, [(rôle, mot), …], nié)` — écrits par `event`, hash-consés — et `liens` une liste de `(source, rôle, cible)` — écrits
# par `accumulate`, une cible « d:… » étant une date (`lien_date`). Chaque module de `poc/ingestion/` qui apporte une relation s'inscrit
# ici ; il reçoit la phrase APRÈS les dates, les noms propres, le titre, les pronoms et les groupes. Exemple : la parenté
# (`parente.py`) rend `("parent", [("enfant", "xawery żuławski"), ("parent", "małgorzata braunek")], False)`.
REGLES_RELATIONS: list = []


def inscrire_regle(regle) -> None:
    """Ajoute une règle d'extraction (voir `REGLES_RELATIONS`) ; les modules l'appellent à l'import."""
    if regle not in REGLES_RELATIONS:
        REGLES_RELATIONS.append(regle)


def charger_regles() -> None:
    """Importe les modules de `poc/ingestion/regles/`, qui s'inscrivent eux-mêmes. Appelée par `Ingestion.__init__`.

    Lancé par son chemin (`python poc/ingestion/vers_takalaya.py`), ce fichier vit sous le nom `__main__`, et les modules de règles,
    qui font `from ingestion.vers_takalaya import inscrire_regle`, s'inscrivent dans une SECONDE copie du module : la boucle de
    `Ingestion.document`, qui lit la liste de `__main__`, ne les voyait pas (constaté le 25 octobre 2026 : aucun rôle `nationalite`
    dans la base). D'où la recopie : après l'import, les règles de la copie importée sont ajoutées à la liste d'ici.
    """
    import ingestion.regles  # noqa: F401  (l'import déclenche les inscriptions)
    import ingestion.vers_takalaya as module_importe
    for regle in module_importe.REGLES_RELATIONS:
        inscrire_regle(regle)


# les règles qui lisent des prédictions faites d'avance sur les mots de la préparation SANS `fusionner_noms_au_de` (voir `operations_du_document`)
MODULES_DES_LECTEURS = frozenset({"ingestion.regles.lecteur_appris", "ingestion.regles.lecteur_paragraphe"})


def _preparer(mots: list[Mot], titre: str | None, groupes_connus: set[str], lg_max: int, operations: list[tuple],
              nouvelles: bool = True, prenom: bool = True) -> tuple[list[Mot], str | None, bool]:
    """La préparation des mots d'un document avant les règles : dates, noms propres (avec ou sans la fusion au « of »), titre, pronoms, sujet
    au titre, identité (ses alias vont dans `operations`), groupes connus, relatives, coréférence (avec ou sans le prénom).

    Exemple : « He was a professor at the University of Bergen. » sous le titre « Bjørn Helland-Hansen » → [bjørn helland hansen, be, a,
    professor, at, the, `university of bergen`] avec `nouvelles` (les étapes du §8.15 : `fusionner_noms_au_de`, le cas « prenom » de la
    coréférence), [… the, university, of, bergen] sans ; rend aussi l'alias du sujet (`ramener_sujet_au_titre`) et si la fusion au « of » a
    changé quelque chose. `prenom=False` : avec la fusion au « of », sans le prénom (les mots de l'extracteur général).
    Ce qu'elle fait : les étapes d'`operations_du_document`, dans leur ordre (voir sa docstring)."""
    mots = detecter_dates(mots)                                        # les dates d'abord (ingestion/dates.py) : « may » d'une date
    mots = fusionner_noms_propres(mots)
    change = False
    if nouvelles:
        fusionnes = fusionner_noms_au_de(mots)                         # « University of Bergen » : un nom (entites.py, PLAN §8.15)
        change = len(fusionnes) != len(mots)
        mots = fusionnes
    mots = ramener_pronoms(fusionner_titre(mots, titre), titre)       # puis les entités (entites.py)
    mots, alias = ramener_sujet_au_titre(mots, titre)                  # le sujet de la première phrase est l'article
    from ingestion.identite import rattacher_document; mots = rattacher_document(mots, titre, operations)  # noqa: E702  chaque nom propre → la graphie de son article (identite.py), l'alias dans operations
    if groupes_connus:
        mots = fusionner_groupes_contigus(mots, groupes_connus, lg_max)
    mots = propager_sujet_relatives(mots)                              # « X is a film directed by Y » : X est le patient de direct
    from ingestion.entites import cas_de_coreference, ramener_references
    cas = cas_de_coreference() if nouvelles and prenom else cas_de_coreference() - {"prenom"}
    faits_avant = lambda fin, m=mots: [e for regle in REGLES_RELATIONS if not getattr(regle, "sans_references", False) for e in regle(m[:fin], titre)[0]]  # noqa: E731
    observer = _CONTEXTE_INGESTION.get("observer_faits_avant")   # la passe de lecture note ce que le lecteur lit ici (passe_lecteur.py) ; l'ingestion n'en pose pas
    mots = ramener_references(mots, titre, faits_avant=observer(faits_avant) if observer else faits_avant, cas=cas)  # « the band », « his father », « Hamasaki » → l'entité désignée (entites.py §8.2.2)
    return mots, alias, change


def operations_du_document(mots: list[Mot], titre: str | None, groupes_connus: set[str], lg_max: int = 0) -> list[tuple]:
    """Tout ce qu'un document analysé donne à écrire dans la base, calculé SANS la base : des tuples sérialisables.

    À quoi ça sert : c'est la moitié coûteuse de l'ingestion (les règles d'entités, les dates, les règles par relation, l'extracteur),
    la seule qui ait besoin de plusieurs cœurs. Comme elle ne touche pas la base, elle tourne dans des processus ouvriers
    (`ingerer_parallele`) ; le processus principal n'a plus qu'à écrire (`Ingestion.appliquer`).
    Exemple : « Cats do not eat vegetables. » sous le titre « Cat » donne `[("document",), ("evenement", "eat",
    [("agent", "cat"), ("patient", "vegetable")], True)]` ; « The black cat » donne `[("document",), ("lien", "black", "attribut", "cat")]`.
    Ce qu'elle fait : fusionne les dates, les noms propres, le titre, les pronoms, les groupes connus (contigus) ; propage le sujet
    aux relatives ; émet l'alias du titre, les liens de dates (naissance, mort, publication, temps), les liens de la parenthèse
    biographique, puis la marque « document » (la provenance), les événements et liens de chaque règle de `REGLES_RELATIONS`, et
    enfin les triplets de l'extracteur : un événement par verbe de la phrase (sa position) et par polarité, un lien de profil pour
    les gouverneurs non verbaux, un compteur « ecartes » pour les triplets sans forme utile. L'ordre des tuples est l'ordre des
    écritures de l'ancienne méthode `Ingestion.document`.
    """
    operations: list[tuple] = []
    bruts = mots                                                       # les mots avant toute fusion (autres_noms.py)
    mots, alias, au_de_change = _preparer(bruts, titre, groupes_connus, lg_max, operations, nouvelles=True)
    # les lecteurs appris lisent des prédictions calculées d'avance sur les mots de la préparation d'AVANT le §8.15 (`passe_lecteur.py`,
    # empreinte `lecteur.cle_entree` : les mots de la phrase et les étendues) ; leur donner les mots fusionnés au « of » ou ramenés par le
    # prénom perdait leurs prédictions (« Zita married … » ramené au titre : la mère écrite par le lecteur disparaissait, 5 faits ; « member of
    # the Gospel Music Hall of Fame » : 3). Ils reçoivent donc la préparation sans ces deux étapes, calculée quand l'une d'elles peut agir.
    from ingestion.entites import cas_de_coreference
    prenoms = prenoms_du_titre(bruts, titre) if titre and correction_active("prenom_du_titre") and "prenom" in cas_de_coreference() else set()
    prenom_present = bool(prenoms) and any(m.categorie == "PROPN" and m.base in prenoms for m in bruts)
    mots_des_lecteurs = _preparer(bruts, titre, groupes_connus, lg_max, [], nouvelles=False)[0] if au_de_change or prenom_present else mots
    # l'extracteur général (`cortex.extraction.triplets`) écrit tout verbe de la phrase avec ses compléments : rattacher au sujet de l'article
    # ses événements par le prénom lui donnait des faits faux (« Man Singh had wanted to marry Krishna Kumari » → marry ; « he married his
    # daughter Bertha to Rudolph » → marry{patient: bertha}) : 4 des 40 opérations nouvelles lues. Il reçoit les mots sans le cas « prenom ».
    mots_de_l_extracteur = _preparer(bruts, titre, groupes_connus, lg_max, [], nouvelles=True, prenom=False)[0] if prenom_present else mots
    if alias and titre and forme_utile(alias):
        operations.append(("lien", forme_du_titre(titre), ROLE_ALIAS, alias))   # « charles saunders →alias→ charles joel saunders »
    # les dates : des liens explicites (naissance, mort, publication, temps) vers leur porteur, en quantités
    for date, role, porteur in regles_dates(mots):
        if forme_utile(porteur) or est_date(porteur):
            operations.append(("lien_date", porteur, role, date))
    for source, role, cible in liens_de_la_parenthese(mots):              # « ( 15 January 1861, Waldsassen – … ) » : les lieux, le nom de naissance
        if forme_utile(source) and forme_utile(cible) and source != cible:
            operations.append(("lien", source, role, cible))
    # les règles d'extraction par relation (REGLES_RELATIONS) : chacune rend des événements et des liens à écrire
    operations.append(("document",))
    for regle in REGLES_RELATIONS:
        evenements_regle, liens_regle = regle(mots_des_lecteurs if getattr(regle, "__module__", "") in MODULES_DES_LECTEURS else mots, titre)
        for verbe, parties, nie in evenements_regle:
            operations.append(("evenement", verbe, list(parties), bool(nie)))
        for source, role, cible in liens_regle:
            if est_date(cible):
                operations.append(("lien_date", source, role, cible))
            elif forme_utile(source) and forme_utile(cible) and source != cible:
                operations.append(("lien", source, role, cible))
    # les autres noms du titre donnés dans la première phrase — après les règles, sans redire un lien qu'une règle a déjà écrit. Essayés et
    # retirés le 26 octobre 2026 : un alias de chaque chaîne de lieux (« okemah oklahoma →alias→ okemah ») et de chaque nom sans son titre
    # (« emperor shizong →alias→ shizong ») ; le banc montait (+123, +14 justes) mais par confusion : la mesure suit `alias` dans les deux
    # sens, « paris france → paris ← paris texas » rend deux villes identiques, et « haile gerima →nationalite→ ethiopia » comptait juste
    # pour « United States » ; la couverture passait de 18 s à 400 s sur 1 000 questions, les triplets « de longueur 0 » de 6 à 62
    deja = {o for o in operations if o[0] == "lien"}
    supplementaires: list[tuple[str, str, str]] = []
    if correction_active("alias_sortie"):
        from ingestion.entites import alias_de_la_premiere_phrase   # « released in the US as Lulu the Tool » : un alias du titre
        supplementaires += alias_de_la_premiere_phrase(mots, titre)
    if titre and correction_active("autres_noms"):
        from ingestion.autres_noms import autres_noms_de_l_article   # « Infante D. Pedro, Duke of Coimbra » dans « Peter, Duke of Coimbra »
        supplementaires += [(forme_du_titre(titre), ROLE_ALIAS, nom) for nom in autres_noms_de_l_article(bruts, titre)]
    for source, role, cible in supplementaires:
        if ("lien", source, role, cible) not in deja and forme_utile(source) and forme_utile(cible) and source != cible:
            deja.add(("lien", source, role, cible))
            operations.append(("lien", source, role, cible))
    # un événement par VERBE DE LA PHRASE (sa position), pas par lemme : deux phrases du même article qui emploient
    # « build » font deux événements
    evenements: dict[tuple[int, bool], tuple[str, list[tuple[str, str]]]] = {}
    ecartes = 0
    from ingestion.regles.lieux import membre_de_liste_admis
    for t in triplets(mots_de_l_extracteur):
        if t.coordonne_a and not membre_de_liste_admis(t.coordonne_a, t.cible):
            continue   # « a British artist, portrait and figurative painter » : « portrait » n'est pas un attribut de Sara Page
        if est_date(t.source):
            # une date dans un événement : la partie `temps`, en quantité (la préposition ne dit rien : « in 1995 » n'est pas un lieu)
            if 0 <= t.position < len(mots_de_l_extracteur) and mots_de_l_extracteur[t.position].categorie == "VERB" and forme_utile(t.cible):
                evenements.setdefault((t.position, t.negation), (t.cible, []))[1].append((ROLE_TEMPS, t.source))
            continue
        if t.source == t.cible or not forme_utile(t.source) or not forme_utile(t.cible):
            ecartes += 1
            continue
        if 0 <= t.position < len(mots_de_l_extracteur) and mots_de_l_extracteur[t.position].categorie == "VERB":
            role = t.role
            if role == "lieu" and t.cible in VERBES_DU_LIEU_NOMME and correction_active("lieux_communs") and not lieu_plausible(t.source, mots_de_l_extracteur):
                role = "circonstance"     # « died at the age of 53 », « died in a car crash » : `die{lieu: age}` était un lieu de mort faux
            elif role in ("possession", "origine") and t.cible == "die" and correction_active("cause_mort"):
                role = "cause"            # « Cooper died of a heart attack » : `die{possession: heart attack}`, la cause de la mort (audit 2, rôle)
            evenements.setdefault((t.position, t.negation), (t.cible, []))[1].append((role, t.source))
        else:
            operations.append(("lien", t.source, t.role, t.cible))
    if ecartes:
        operations.append(("ecartes", ecartes))
    for (_, nie), (verbe, parties) in evenements.items():
        operations.append(("evenement", verbe, parties, nie))
    operations = lieux_par_la_parenthese_brute(operations, titre, _CONTEXTE_INGESTION.get("texte_en_cours"))
    return operations_a_la_cle(identites_sans_gentile(operations), titre)


MARQUES_DE_NAISSANCE = frozenset({"born", "b", "née", "nee", "baptised", "baptized", "bapt", "christened"})
MARQUES_DE_MORT = frozenset({"died", "d", "death", "killed", "executed"})
TIRET_DE_PARENTHESE = re.compile(r"\s*[–—]\s*|\s+-\s+|(?<=\d)-(?=\s*\D)|^\s*-\s*")


def moities_de_la_parenthese(texte: str | None) -> tuple[str, str] | None:
    """La parenthèse biographique du début du texte brut, coupée au tiret : (avant, après), en minuscules, sans ponctuation.

    À quoi ça sert : le cache d'analyse a perdu les tirets et les parenthèses — « Matteo II Visconti (– Saronno, 29 September 1355) » y est
    [matteo ii visconti, saronno, 29, september, 1355] ; la règle des lieux prend le lieu devant l'unique date pour une naissance. Le texte
    brut dit de quel côté du tiret est chaque lieu.
    Exemple : « Matteo II Visconti (– Saronno, 29 September 1355) was co-ruler of Milan » → ("", "saronno 29 september 1355") ; « Christina of
    Saxony (b. Torgau, 25 December 1461 – d. Odense, 8 December 1521), was … » → ("b torgau 25 december 1461", "d odense 8 december
    1521") ; « Roberto Rodríguez Ruelas (Mexico City, 1909-1995) » → ("mexico city 1909", "1995") ; sans parenthèse dans les 200 premiers
    caractères, ou sans tiret dedans → None.
    Ce qu'elle fait : la première parenthèse ouverte avant le 200e caractère, jusqu'à sa fermeture (une parenthèse intérieure est sautée) ;
    le premier tiret (demi-cadratin, cadratin, trait d'union entouré d'espaces, ou collé à une année et suivi d'autre chose qu'un chiffre)."""
    if not texte:
        return None
    ouverte = texte.find("(")
    if ouverte < 0 or ouverte > 200:
        return None
    profondeur, fin = 0, None
    for i in range(ouverte, min(len(texte), ouverte + 400)):
        if texte[i] == "(":
            profondeur += 1
        elif texte[i] == ")":
            profondeur -= 1
            if profondeur == 0:
                fin = i
                break
    if fin is None:
        return None
    dedans = texte[ouverte + 1:fin]
    coupe = TIRET_DE_PARENTHESE.search(dedans)
    if coupe is None:
        return None

    def propre(t: str) -> str:
        return re.sub(r"\s+", " ", re.sub(r"[^\w\s']", " ", t.replace("-", " "))).strip().lower()
    return propre(dedans[:coupe.start()]), propre(dedans[coupe.end():])


def lieux_par_la_parenthese_brute(operations: list[tuple], titre: str | None, texte: str | None) -> list[tuple]:
    """Les lieux de naissance et de mort du sujet de l'article remis du bon côté du tiret de sa parenthèse biographique (PLAN §8.15).

    Exemple : « Matteo II Visconti (– Saronno, 29 September 1355) » : la règle des lieux écrit `matteo ii visconti →lieu_naissance→ saronno` ;
    « saronno » n'est qu'après le tiret → `→lieu_mort→ saronno`. « María Díaz de Padilla (1334 –Seville, July 1361) » de même. « (Paris, 1900
    – Paris, 1980) » : des deux côtés, rien ne change.
    Ce qu'elle fait : sans texte brut (ingestion séquentielle, tests), rien ; sinon `moities_de_la_parenthese` ; pour chaque lien
    `lieu_naissance` / `lieu_mort` dont la source est le titre de l'article (sa forme), le premier maillon du lieu (`lieux.decouper_chaine`)
    cherché comme suite de mots dans chaque moitié : seulement après le tiret → `lieu_mort`, seulement avant → `lieu_naissance` — sauf
    quand la moitié porte une marque contraire (« born », « b. » après le tiret ; « died », « d. » avant). Témoin :
    `CORTEX_SANS_CORRECTION=parenthese_brute`."""
    if not texte or not titre or not correction_active("parenthese_brute"):
        return operations
    moities = moities_de_la_parenthese(texte)
    if moities is None:
        return operations
    avant, apres = (f" {m} " for m in moities)
    from ingestion.regles.lieux import ROLE_LIEU_MORT, ROLE_LIEU_NAISSANCE, decouper_chaine
    sujet = forme_du_titre(titre)
    sortie = []
    for o in operations:
        if o[0] == "lien" and o[1] == sujet and o[2] in (ROLE_LIEU_NAISSANCE, ROLE_LIEU_MORT):
            maillons = decouper_chaine(o[3])
            premier = f" {(maillons[0] if maillons else o[3]).replace('-', ' ')} "
            dans_avant, dans_apres = premier in avant, premier in apres
            # une marque explicite l'emporte sur le côté du tiret : « (– born in 1946 in Khenifra) » est une naissance
            if dans_apres and not dans_avant and o[2] == ROLE_LIEU_NAISSANCE and not MARQUES_DE_NAISSANCE & set(apres.split()):
                o = ("lien", o[1], ROLE_LIEU_MORT, o[3])
            elif dans_avant and not dans_apres and o[2] == ROLE_LIEU_MORT and not MARQUES_DE_MORT & set(avant.split()):
                o = ("lien", o[1], ROLE_LIEU_NAISSANCE, o[3])
        sortie.append(o)
    return sortie


def identites_sans_gentile(operations: list[tuple]) -> list[tuple]:
    """Les liens `identite` réécrits vers le métier seul : `trenor w. park →identite→ american lawyer` devient `… →identite→ lawyer`.

    À quoi ça sert : le nœud fusionné « american lawyer » ne partage rien avec « lawyer » ; deux avocats de pays différents n'avaient aucun
    métier commun dans la base, et la question « quel est le métier de X » lisait « american lawyer ». La réécriture se fait ici, sur les
    opérations, pour toucher toutes les sources du lien (l'attribut d'une copule et l'apposition lues par l'extracteur, l'« occupation » du
    lecteur appris, `regles/lecteur_appris.py`) ; la nationalité est déjà écrite par la règle de l'attribut (`regles/lieux.py`).
    Exemple : `("lien", "naheed shabbir", "identite", "pakistani television actress")` → `("lien", "naheed shabbir", "identite",
    "television actress")` ; `("lien", "x", "identite", "american football player")` reste tel quel.
    Ce qu'elle fait : applique `lieux.metier_sans_gentile` aux deux bouts de chaque lien `identite` (l'apposition l'écrit de la description
    vers le nom : `american lawyer →identite→ x`) ; écarte le lien devenu réflexif.
    """
    from ingestion.regles.lieux import metier_sans_gentile
    sortie = []
    for o in operations:
        if o[0] == "lien" and o[2] == "identite":
            source, cible = metier_sans_gentile(o[1]), metier_sans_gentile(o[3])
            if source == cible:
                continue
            o = ("lien", source, "identite", cible)
        sortie.append(o)
    return sortie


def operations_a_la_cle(operations: list[tuple], titre: str | None) -> list[tuple]:
    """Les opérations d'un article homonyme réécrites sur sa clé : la forme courte du titre devient la clé complète, et la forme courte
    est reliée à la clé par `precise` (et la clé à elle par `generalise`) : le nœud partagé, un lien par homonyme.

    À quoi ça sert : toute la chaîne (fusion du titre, pronoms, sujet au titre, identité, règles, extracteur) écrit le sujet de l'article sous
    `forme_du_titre(titre)` — c'est sous cette forme qu'elle le trouve dans le texte. Pour « The Uninvited Guest (1923 film) », c'était aussi le
    nœud des trois autres « The Uninvited Guest » : la base leur donnait huit réalisateurs. La substitution se fait une fois, à la fin, sur les
    chaînes écrites, pour que les règles qui comparent un mot à `forme_du_titre(titre)` restent justes.
    Exemple : titre « Fame (1936 film) », `fame` partagée → `("evenement", "direct", [("agent", "leslie s. hiscott"), ("patient", "fame")],
    False)` devient `… ("patient", "fame (1936 film)") …`, et `("lien", "fame", "precise", "fame (1936 film)")`, `("lien", "fame (1936 film)",
    "generalise", "fame")` sont ajoutés à la fin.
    Pourquoi plus `alias` (26 octobre 2026) : `alias` veut dire « la même chose écrite autrement », et les lecteurs le traversent sans
    compter de saut ; « fame » et « fame (1936 film) » ne sont pas la même chose (le nœud court porte aussi l'autre film et les mentions
    des autres articles). Les lecteurs écartaient ce lien un par un (`couverture.est_lien_d_homonyme`), le marcheur non. `precise` est un pas
    ordinaire. Témoin : `CORTEX_SANS_CORRECTION=cle_precise` (l'ancien lien `alias`).
    Ce qu'elle fait : rien si la clé du sujet (`entites.cle_du_sujet`) est la forme du titre ; sinon remplace chaque nom (pas les verbes ni
    les rôles) égal à la forme courte par la clé, dans les liens, les dates et les parties d'événements. Un mot commun de même forme dans le
    texte (« rose to fame » dans « Fame (1936 film) ») suit aussi : 51 des 3 431 articles homonymes des contextes du dev, comme avant la clé.
    """
    if not titre:
        return operations
    cle, courte = cle_du_sujet(titre), forme_du_titre(titre)
    if cle == courte:
        return operations
    def nom(x):
        return cle if x == courte else x
    sortie: list[tuple] = []
    for o in operations:
        if o[0] == "lien":
            o = ("lien", nom(o[1]), o[2], nom(o[3]))
        elif o[0] == "lien_date":
            o = ("lien_date", nom(o[1]), o[2], o[3])
        elif o[0] == "evenement":
            o = ("evenement", o[1], [(r, nom(p)) for r, p in o[2]], o[3])
        sortie.append(o)
    if forme_utile(courte):                                   # « it » (« It (2017 film) ») n'est pas une notion : pas de nœud partagé
        if correction_active("cle_precise"):
            from ingestion.precisions import ROLE_GENERALISE, ROLE_PRECISE
            sortie.append(("lien", courte, ROLE_PRECISE, cle))
            sortie.append(("lien", cle, ROLE_GENERALISE, courte))
        else:
            sortie.append(("lien", courte, ROLE_ALIAS, cle))
    return sortie


def nom_de_date(texte: str, unite_date: int) -> tuple:
    """Le nom, pour `write_batch` (takalaya D129), de la quantité d'une date : `date{valeur: n}`, gardée dans le cache de la session sous
    son texte, comme `Ingestion.quantite_date` la garde dans `dates_cache` : `quantity` n'est appelé qu'à la première rencontre du texte.

    Exemple : `nom_de_date("d:1877-05-13", 107)` → `("cache", "d:1877-05-13", ("quantity", 107, ("number", "18770513")))`. Deux textes de
    même valeur (« d:1877-5-13 ») ont deux clés : `quantity` est appelé deux fois, comme par `quantite_date` (la seconde compte une lecture
    de plus de la quantité, hash-consée)."""
    return ("cache", texte, ("quantity", unite_date, ("number", valeur_de_date(texte))))


def lots_nommes_vides() -> tuple[list, Counter, list, list]:
    """Un accumulateur de lots nommés vide, que `operations_nommees` remplit : (morceaux, compteurs, exemples d'erreurs, [documents]).
    Exemple : `lots = lots_nommes_vides()` ; `operations_nommees(ops, "Dam", ids, lots)` ; `lots[3][0]` vaut 1 (un document)."""
    return [], Counter(), [], [0]


def operations_nommees(operations: list[tuple], titre: str | None, ids_fixes: tuple[int, int, int], lots: tuple) -> None:
    """Le travail d'un OUVRIER de la passe 2 pour l'écriture par lots nommés (takalaya D129, `CORTEX_ECRITURE=write_batch`) : les
    opérations de Cortex d'un document deviennent des opérations de `write_batch`, mots, rôles, titre et dates donnés par leur NOM.

    À quoi ça sert : l'écrivain principal ne traduit plus rien (ni mot → id, ni rôle → id, ni date → quantité) : un `write_batch` par tâche
    de ~1 000 documents, au lieu de quatre appels au pont par événement et d'un par lien. Les ids sont alloués par takalaya au moment où
    chaque nom est résolu, dans l'ordre des appels un à un d'`appliquer` : même base, octet pour octet.
    Exemple : `[("document",), ("lien", "charles saunders", "alias", "charles joel saunders"), ("evenement", "direct", [("agent",
    "charles brabin"), ("moment", "d:1932")], False)]`, titre « The Mask of Fu Manchu », `ids_fixes` = (date 107, polarité 61, non 63) →
    `("resolve", ("in", "doc", "The Mask of Fu Manchu"))`, `("accumulate", "charles saunders", "alias", "charles joel saunders", 1)`,
    `("event", "direct", [("agent", "charles brabin"), ("moment", ("cache", "d:1932", …))], ("in", "doc", "The Mask of Fu Manchu"))`.
    Ce qu'elle fait : ajoute à `lots` (`lots_nommes_vides`), sans la base : chaque opération va dans le lot en cours (le dernier morceau
    `("lot", ops)`), sauf un événement de plus de `PARTIES_MAX` parties, qui devient un morceau `("reference", verbe, parties, nié,
    titre ou None)` écrit par le chemin de référence (`Ingestion.evenement` : découpe ou troncature). Les compteurs qui ne dépendent pas de
    la base sont comptés ici, en supposant chaque écriture acceptée (l'écrivain retire un refus) ; un lien réflexif n'est pas écrit.
    """
    morceaux, compteurs, erreurs, documents = lots
    unite_date, polarite, non = ids_fixes
    if not morceaux or morceaux[-1][0] != "lot":
        morceaux.append(("lot", []))
    ops = morceaux[-1][1]
    doc = None
    for operation in operations:
        genre = operation[0]
        if genre == "lien":
            _, source, nom_role, cible = operation
            if source == cible:
                compteurs["liens_reflexifs_ignores"] += 1
                continue
            ops.append(("accumulate", source, nom_role, cible, 1))
            compteurs["liens"] += 1
        elif genre == "evenement":
            _, verbe, parties, nie = operation
            if len(parties) > PARTIES_MAX:
                morceaux.append(("reference", verbe, parties, nie, titre if doc is not None else None))
                morceaux.append(("lot", []))
                ops = morceaux[-1][1]
                continue
            parts = [(r, nom_de_date(v, unite_date) if v[:2] == "d:" and est_date(v) else v) for r, v in parties]
            if nie:
                parts.append((polarite, non))
                compteurs["evenements_nies"] += 1
            ops.append(("event", verbe, parts, doc))
            compteurs["evenements"] += 1
        elif genre == "lien_date":
            _, porteur, nom_role, date = operation
            ops.append(("accumulate", porteur, nom_role, nom_de_date(date, unite_date), 1))
            compteurs["liens_dates"] += 1
        elif genre == "document":
            doc = ("in", LANGUE_DOCUMENTS, titre) if titre else None
            if doc is not None:
                ops.append(("resolve", doc))
        elif genre == "ecartes":
            compteurs["triplets_ecartes"] += operation[1]
        elif genre == "erreur_document":
            compteurs["documents_en_erreur"] += 1
            if len(erreurs) < DOCUMENTS_EN_ERREUR_MAX:
                erreurs.append({"titre": operation[1], "erreur": operation[2]})
        else:
            raise ValueError(f"opération inconnue : {genre!r}")
    documents[0] += 1


class Ingestion:
    """L'écriture dans takalaya, avec ses caches (un mot → son id, un rôle → son id) et ses compteurs.

    Exemple : `ing = Ingestion(t)` ; `ing.document(mots, "April")` écrit les événements et les liens d'un article ;
    `ing.rapport()` rend les compteurs (événements, liens, erreurs…).
    """

    def __init__(self, base, groupes_connus: set[str] | None = None) -> None:
        charger_regles()
        self.base = base
        self.groupes_connus, self.index = index_groupes(groupes_connus or set())
        self.lg_max = self.index["lg_max"]
        self.notions: dict[str, int] = {}
        self.roles: dict[str, int] = {}
        preparer_la_prose(base)          # V3 (D84) : `polarité` et `non` sont des données de `schéma:prose`, créé ici avant le premier mot
        self.par_lots = ecrit_par_lots(base)   # V3 (D101), sur demande : `event_batch` / `accumulate_batch` (`appliquer_par_lots`)
        self.nommee = ecrit_par_lots_nommes(base)   # takalaya D129, `CORTEX_ECRITURE=write_batch` : `write_batch` (`ecrire_nommees`)
        self.non = base.vocabulary_id("non")
        self.polarite = base.vocabulary_id("polarité")
        self.evenements_distincts = 0   # les événements créés (un id neuf) : un compteur, pas l'ensemble des ids (862 Mo pour 10,4 M ids)
        self.compteurs: Counter[str] = Counter()
        self.unite_date = base.intern("date")
        self.dates_cache: dict[str, int] = {}
        self.refus: dict[str, dict] = {}
        self.temps_ecrivain = [0.0, 0.0]   # l'ingestion parallèle : (décodage des paquets des ouvriers, écriture), secondes de mur

    def ids_fixes(self) -> tuple[int, int, int]:
        """Les ids que les ouvriers de l'écriture par lots nommés donnent tels quels : (`date`, `polarité`, `non`), fixés à la création de
        l'écrivain. Exemple : sur une base neuve V3, `(107, 61, 63)` (les deux derniers viennent de `schéma:prose`)."""
        return self.unite_date, self.polarite, self.non

    def quantite_date(self, base_date: str) -> int:
        """La quantité takalaya d'une date : `date{valeur: 18991206}`, hash-consée (la même date → le même id), en cache.

        Avec l'écriture par lots nommés, le cache est celui de la session de takalaya (`nom_de_date`), partagé avec les lots : une date vue
        ici (le chemin de référence, un événement de plus de `PARTIES_MAX` parties) puis dans un lot n'appelle `quantity` qu'une fois."""
        if self.nommee:
            ids, refus, _ = self.base.write_batch([("resolve", nom_de_date(base_date, self.unite_date))])
            if refus:
                raise RuntimeError(refus[0][1])
            return ids[0]
        q = self.dates_cache.get(base_date)
        if q is None:
            q = self.base.quantity(self.unite_date, self.base.number(valeur_de_date(base_date)), None)
            self.dates_cache[base_date] = q
        return q

    def lien_date(self, porteur: str, role: str, date: str) -> None:
        """`porteur →rôle→ date{valeur: n}`, +1 : « dawley →naissance→ d:1877-05-13 »."""
        try:
            self.base.accumulate(self.notion(porteur), self.role(role), self.quantite_date(date), 1)
            self.compteurs["liens_dates"] += 1
        except Exception as erreur:
            self.compteurs["erreurs_lien"] += 1
            self.noter_refus(f"lien_date : {erreur}", (porteur, role, date))

    def noter_refus(self, motif: str, exemple) -> None:
        """Un refus de takalaya, compté par motif (son message) avec trois exemples : `rapport()["refus_par_motif"]`.

        À quoi ça sert : chaque refus est un fait perdu ; le compteur seul (`erreurs_lien`) ne disait pas lequel ni pourquoi (c'est ainsi que
        59 657 événements ont été perdus quand « temps » était un rôle réservé). Exemple : `{"lien : lien réflexif": {"n": 359, "exemples":
        [["robert le maçon", "alias", "robert le maçon"], …]}}`.
        """
        entree = self.refus.setdefault(motif, {"n": 0, "exemples": []})
        entree["n"] += 1
        if len(entree["exemples"]) < 3:
            entree["exemples"].append(exemple)

    def notion(self, texte: str) -> int:
        """L'id d'un mot (créé s'il manque), mis en cache : `intern` ne traverse le pont qu'une fois par mot."""
        node_id = self.notions.get(texte)
        if node_id is None:
            node_id = self.base.intern(texte)
            self.notions[texte] = node_id
        return node_id

    def role(self, nom: str) -> int:
        node_id = self.roles.get(nom)
        if node_id is None:
            node_id = self.base.role(nom)
            self.roles[nom] = node_id
        return node_id

    def document(self, mots: list[Mot], titre: str | None = None) -> None:
        """Un document analysé → ses événements et ses liens dans la base.

        Ce qu'elle fait : calcule les opérations du document (`operations_du_document`, sans la base), puis les écrit
        (`appliquer`). Les deux moitiés sont séparées pour que la première tourne dans des processus ouvriers (`ingerer_parallele`).
        """
        self.appliquer(operations_sures(mots, titre, self.groupes_connus, self.lg_max), titre)

    def appliquer(self, operations: list[tuple], titre: str | None = None) -> None:
        """Écrit dans la base les opérations d'un document, dans leur ordre.

        Exemple : `appliquer([("lien", "charles saunders", "alias", "charles joel saunders"), ("document",),
        ("evenement", "direct", [("agent", "charles brabin"), ("patient", "the mask of fu manchu")], False)], "The Mask of Fu Manchu")`
        écrit un lien de profil, interne le titre dans la langue « doc », puis un événement avec ce titre pour provenance.
        Ce qu'elle fait : une opération est un tuple dont le premier élément dit quoi écrire — « lien » (`accumulate`), « lien_date »
        (`accumulate` vers une quantité date), « document » (`intern_in` du titre : la provenance des événements qui suivent),
        « evenement » (`event` + `add_provenance`), « ecartes » (compteur `triplets_ecartes`, rien n'est écrit). L'ordre des appels à la
        base est exactement celui de l'ancienne méthode `document`, pour que les ids attribués soient les mêmes.
        """
        # le chemin rapide des deux opérations les plus nombreuses (« lien » et « evenement » : 96 % sur Wikipédia), écrit en ligne avec des
        # noms locaux : 2,76 → 1,95 à 2,06 µs par opération sur 1,5 M opérations de Wikipédia ; les appels à la base sont les mêmes, dans le même ordre (`lien`,
        # `evenement`, `evenement_ids` restent la référence et servent les cas rares : refus, plus de PARTIES_MAX parties)
        if self.nommee:
            lots = lots_nommes_vides()
            operations_nommees(operations, titre, self.ids_fixes(), lots)
            self.ecrire_nommees(lots)
            return
        if self.par_lots:
            self.appliquer_par_lots(operations, titre)
            return
        base, notions, roles, compteurs = self.base, self.notions, self.roles, self.compteurs
        notion, role, accumulate, event, allocated = self.notion, self.role, base.accumulate, base.event, base.allocated
        doc_node = None
        for operation in operations:
            genre = operation[0]
            if genre == "lien":
                _, source, nom_role, cible = operation
                if source == cible:
                    compteurs["liens_reflexifs_ignores"] += 1
                    continue
                try:
                    s_id = notions.get(source)
                    if s_id is None:
                        s_id = notion(source)
                    r_id = roles.get(nom_role)
                    if r_id is None:
                        r_id = role(nom_role)
                    c_id = notions.get(cible)
                    if c_id is None:
                        c_id = notion(cible)
                    accumulate(s_id, r_id, c_id, 1)
                    compteurs["liens"] += 1
                except Exception as erreur:  # refus de takalaya : compté par motif, pas fatal
                    compteurs["erreurs_lien"] += 1
                    self.noter_refus(f"lien : {erreur}", (source, nom_role, cible))
            elif genre == "evenement":
                _, verbe, parties, nie = operation
                if len(parties) > PARTIES_MAX:
                    self.evenement(verbe, parties, nie, doc_node)   # découpe ou troncature : le chemin de référence
                    continue
                vues: set[tuple[int, int]] = set()
                parts_ids: list[tuple[int, int]] = []
                for nom_role, source in parties:
                    r_id = roles.get(nom_role)
                    if r_id is None:
                        r_id = role(nom_role)
                    if source[:2] == "d:" and est_date(source):
                        p_id = self.quantite_date(source)
                    else:
                        p_id = notions.get(source)
                        if p_id is None:
                            p_id = notion(source)
                    paire = (r_id, p_id)
                    if paire not in vues:
                        vues.add(paire)
                        parts_ids.append(paire)
                if nie:
                    parts_ids.append((self.polarite, self.non))
                try:
                    tete = notions.get(verbe)
                    if tete is None:
                        tete = notion(verbe)
                    alloues = allocated()
                    e = event(tete, parts_ids)
                except Exception as erreur:
                    compteurs["erreurs_evenement"] += 1
                    self.noter_refus(f"événement : {erreur}", (verbe, [(base.name(r), base.name(q)) for r, q in parts_ids]))
                    continue
                compteurs["evenements"] += 1
                if nie:
                    compteurs["evenements_nies"] += 1
                if allocated() != alloues:
                    self.evenements_distincts += 1
                if doc_node is not None:
                    base.add_provenance(e, doc_node)
            elif genre == "lien_date":
                self.lien_date(operation[1], operation[2], operation[3])
            elif genre == "document":
                doc_node = self.base.intern_in(LANGUE_DOCUMENTS, titre) if titre else None
            elif genre == "evenement":
                self.evenement(operation[1], operation[2], operation[3], doc_node)
            elif genre == "ecartes":
                self.compteurs["triplets_ecartes"] += operation[1]
            elif genre == "erreur_document":
                self.compteurs["documents_en_erreur"] += 1
                exemples = self.__dict__.setdefault("exemples_erreurs", [])
                if len(exemples) < DOCUMENTS_EN_ERREUR_MAX:
                    exemples.append({"titre": operation[1], "erreur": operation[2]})
            else:
                raise ValueError(f"opération inconnue : {genre!r}")

    def ecrire_nommees(self, lots: tuple) -> int:
        """Le travail de l'écrivain PRINCIPAL avec l'écriture par lots nommés : écrit les lots qu'un ouvrier a construits
        (`operations_nommees`), dans l'ordre ; rend le nombre de documents.

        Exemple : les lots d'une tâche de 1 000 documents de 2Wiki → un `write_batch` de ~40 000 opérations (plus un appel au chemin de
        référence par événement de plus de `PARTIES_MAX` parties). Ce qu'elle fait : ajoute les compteurs de l'ouvrier ; pour chaque morceau,
        `write_batch(ops)` (GIL relâché) ou `evenement` (le chemin de référence, ses dates par le cache de la session, `quantite_date`) ;
        `evenements_distincts` += les événements neufs que `write_batch` rend ; chaque refus retire ce que l'ouvrier avait compté comme
        écrit et est noté avec le même motif et le même exemple qu'`appliquer` un à un (`noter_refus`)."""
        debut = time.perf_counter()
        morceaux, compteurs_ouvrier, erreurs, documents = lots
        base, compteurs = self.base, self.compteurs
        compteurs.update(compteurs_ouvrier)
        if erreurs:
            exemples = self.__dict__.setdefault("exemples_erreurs", [])
            exemples.extend(erreurs[:max(0, DOCUMENTS_EN_ERREUR_MAX - len(exemples))])
        for morceau in morceaux:
            if morceau[0] == "reference":
                _, verbe, parties, nie, titre = morceau
                self.evenement(verbe, parties, nie, base.intern_in(LANGUE_DOCUMENTS, titre) if titre else None)
                continue
            ops = morceau[1]
            if not ops:
                continue
            _, refus, neufs = base.write_batch(ops)
            self.evenements_distincts += neufs
            for i, message in refus:
                self.compter_refus_nomme(ops[i], message)
        self.temps_ecrivain[1] += time.perf_counter() - debut
        return documents[0]

    def compter_refus_nomme(self, op: tuple, message: str) -> None:
        """Un refus d'une opération de `write_batch` : le compte de l'ouvrier corrigé, le motif noté comme par `appliquer` un à un.
        Exemple : `("accumulate", "a", "polarité", "dog", 1)` refusé → `liens` −1, `erreurs_lien` +1, motif « lien : la valeur … »,
        exemple `("a", "polarité", "dog")` ; un événement refusé : son exemple `(verbe, [(nom du rôle, nom de la partie), …])`, lu sur les ids
        que takalaya a déjà résolus (aucun id n'est alloué ici)."""
        compteurs = self.compteurs
        genre = op[0]
        if genre == "accumulate":
            cible = op[3]
            if isinstance(cible, tuple) and cible[0] == "cache":
                compteurs["liens_dates"] -= 1
                compteurs["erreurs_lien"] += 1
                self.noter_refus(f"lien_date : {message}", (op[1], op[2], cible[1]))
            else:
                compteurs["liens"] -= 1
                compteurs["erreurs_lien"] += 1
                self.noter_refus(f"lien : {message}", (op[1], op[2], cible))
        elif genre == "event":
            _, verbe, parts, _ = op
            nie = bool(parts) and parts[-1] == (self.polarite, self.non)
            compteurs["evenements"] -= 1
            if nie:
                compteurs["evenements_nies"] -= 1
            compteurs["erreurs_evenement"] += 1
            vues: set[tuple[int, int]] = set()
            parts_ids: list[tuple[int, int]] = []
            for r, v in (parts[:-1] if nie else parts):
                paire = (r if isinstance(r, int) else self.role(r),
                         v if isinstance(v, int) else self.quantite_date(v[1]) if isinstance(v, tuple) else self.notion(v))
                if paire not in vues:
                    vues.add(paire)
                    parts_ids.append(paire)
            if nie:
                parts_ids.append((self.polarite, self.non))
            self.noter_refus(f"événement : {message}", (verbe, [(self.base.name(r), self.base.name(q)) for r, q in parts_ids]))
        else:   # un titre refusé : `appliquer` un à un lèverait (`intern_in` n'y est pas gardé) — on lève aussi
            raise RuntimeError(f"write_batch : {op!r} refusé : {message}")

    def appliquer_par_lots(self, operations: list[tuple], titre: str | None = None) -> None:
        """`appliquer` pour takalaya V3 : les liens et les événements écrits par lots (`accumulate_batch`, `event_batch`, D101).

        À quoi ça sert : un appel au pont par lot au lieu de quatre par événement (`allocated`, `event`, `allocated`, `add_provenance`) et
        d'un par lien. La base écrite est la même, octet pour octet, que par `appliquer` un à un (test
        `test_ingestion_par_lots_donne_la_meme_base` ; 2wiki-contextes et 2wiki-tout entiers, `cmp`). Employée seulement avec
        `CORTEX_ECRITURE_PAR_LOTS=1` : mesurée plus lente que l'écriture un à un sur 2Wiki (`transition_v3.ecrit_par_lots`).
        Exemple : `[("document",), ("lien", "a", "alias", "b"), ("lien", "b", "dans", "c"), ("evenement", "direct", [...], False)]`
        → un `intern_in` (le titre), un `accumulate_batch` de deux liens, un `event_batch` d'un événement.
        Ce qu'elle fait : les opérations sont gardées dans un lot tant qu'elles sont de la même sorte (lien ou événement) et que tous leurs
        mots, rôles et dates ont déjà un id ; le lot est écrit avant tout appel qui peut allouer un id (un mot, un rôle ou une date pas
        encore vus, le titre, les chemins de référence `evenement` et `lien_date`) et avant une opération d'une autre sorte. Ainsi les
        écritures arrivent à la base dans l'ordre exact d'`appliquer`, et les ids alloués sont les mêmes. Les refus sont comptés par motif
        avec les mêmes messages ; `evenements_distincts` lit le drapeau « composé neuf » qu'`event_batch` rend pour chaque événement.
        """
        base, notions, roles, compteurs = self.base, self.notions, self.roles, self.compteurs
        notion, role = self.notion, self.role
        doc_node = None
        liens: list[tuple[int, int, int, int]] = []          # (source, rôle, cible, 1) en attente
        exemples_liens: list[tuple[str, str, str]] = []
        evenements: list[tuple[int, list[tuple[int, int]], int | None]] = []   # (tête, parties, document) en attente
        nies: list[bool] = []
        verbes: list[str] = []

        def ecrire_les_liens() -> None:
            for refus, exemple in zip(base.accumulate_batch(liens), exemples_liens):
                if refus is None:
                    compteurs["liens"] += 1
                else:
                    compteurs["erreurs_lien"] += 1
                    self.noter_refus(f"lien : {refus}", exemple)
            liens.clear()
            exemples_liens.clear()

        def ecrire_les_evenements() -> None:
            for (e, neuf, refus), (_, parts_ids, _), nie, verbe in zip(base.event_batch(evenements), evenements, nies, verbes):
                if refus is not None:
                    compteurs["erreurs_evenement"] += 1
                    self.noter_refus(f"événement : {refus}", (verbe, [(base.name(r), base.name(q)) for r, q in parts_ids]))
                    continue
                compteurs["evenements"] += 1
                if nie:
                    compteurs["evenements_nies"] += 1
                if neuf:
                    self.evenements_distincts += 1
            evenements.clear()
            nies.clear()
            verbes.clear()

        def vider() -> None:
            if liens:
                ecrire_les_liens()
            if evenements:
                ecrire_les_evenements()

        for operation in operations:
            genre = operation[0]
            if genre == "lien":
                _, source, nom_role, cible = operation
                if source == cible:
                    compteurs["liens_reflexifs_ignores"] += 1
                    continue
                if evenements:
                    ecrire_les_evenements()
                s_id, r_id, c_id = notions.get(source), roles.get(nom_role), notions.get(cible)
                if s_id is None or r_id is None or c_id is None:
                    if liens:
                        ecrire_les_liens()        # un id peut être alloué : tout ce qui précède est écrit d'abord
                    try:
                        if s_id is None:
                            s_id = notion(source)
                        if r_id is None:
                            r_id = role(nom_role)
                        if c_id is None:
                            c_id = notion(cible)
                    except Exception as erreur:   # refus de takalaya : compté par motif, comme dans `appliquer`
                        compteurs["erreurs_lien"] += 1
                        self.noter_refus(f"lien : {erreur}", (source, nom_role, cible))
                        continue
                liens.append((s_id, r_id, c_id, 1))
                exemples_liens.append((source, nom_role, cible))
            elif genre == "evenement":
                _, verbe, parties, nie = operation
                if liens:
                    ecrire_les_liens()
                if len(parties) > PARTIES_MAX:
                    if evenements:
                        ecrire_les_evenements()
                    self.evenement(verbe, parties, nie, doc_node)   # découpe ou troncature : le chemin de référence
                    continue
                vues: set[tuple[int, int]] = set()
                parts_ids: list[tuple[int, int]] = []
                for nom_role, source in parties:
                    r_id = roles.get(nom_role)
                    if r_id is None:
                        if evenements:
                            ecrire_les_evenements()
                        r_id = role(nom_role)
                    if source[:2] == "d:" and est_date(source):
                        p_id = self.dates_cache.get(source)
                        if p_id is None:
                            if evenements:
                                ecrire_les_evenements()
                            p_id = self.quantite_date(source)
                    else:
                        p_id = notions.get(source)
                        if p_id is None:
                            if evenements:
                                ecrire_les_evenements()
                            p_id = notion(source)
                    paire = (r_id, p_id)
                    if paire not in vues:
                        vues.add(paire)
                        parts_ids.append(paire)
                if nie:
                    parts_ids.append((self.polarite, self.non))
                tete = notions.get(verbe)
                if tete is None:
                    if evenements:
                        ecrire_les_evenements()
                    try:
                        tete = notion(verbe)
                    except Exception as erreur:
                        compteurs["erreurs_evenement"] += 1
                        self.noter_refus(f"événement : {erreur}", (verbe, [(base.name(r), base.name(q)) for r, q in parts_ids]))
                        continue
                evenements.append((tete, parts_ids, doc_node))
                nies.append(nie)
                verbes.append(verbe)
            else:
                vider()                          # les autres opérations passent par le chemin de référence, après le lot
                if genre == "lien_date":
                    self.lien_date(operation[1], operation[2], operation[3])
                elif genre == "document":
                    doc_node = self.base.intern_in(LANGUE_DOCUMENTS, titre) if titre else None
                elif genre == "ecartes":
                    self.compteurs["triplets_ecartes"] += operation[1]
                elif genre == "erreur_document":
                    self.compteurs["documents_en_erreur"] += 1
                    exemples = self.__dict__.setdefault("exemples_erreurs", [])
                    if len(exemples) < DOCUMENTS_EN_ERREUR_MAX:
                        exemples.append({"titre": operation[1], "erreur": operation[2]})
                else:
                    raise ValueError(f"opération inconnue : {genre!r}")
        vider()

    def lien(self, source: str, role: str, cible: str) -> None:
        """Un lien de profil `source →rôle→ cible`, +1."""
        if source == cible:
            # « les trottoirs de bangkok →alias→ les trottoirs de bangkok » (identite.py, 359 sur 2wiki-contextes le 26 octobre 2026) : un
            # lien d'une notion vers elle-même ne dit rien, takalaya le refuse (D12) ; compté à part, ce n'est pas un fait perdu
            self.compteurs["liens_reflexifs_ignores"] += 1
            return
        try:
            self.base.accumulate(self.notion(source), self.role(role), self.notion(cible), 1)
            self.compteurs["liens"] += 1
        except Exception as erreur:  # refus de takalaya : compté par motif, pas fatal
            self.compteurs["erreurs_lien"] += 1
            self.noter_refus(f"lien : {erreur}", (source, role, cible))

    def evenement(self, verbe: str, parties: list[tuple[str, str]], nie: bool, doc_node: int | None) -> None:
        """Un événement `verbe{rôle: mot, …[, polarité: non]}`, hash-consé ; sa provenance."""
        vues: set[tuple[int, int]] = set()
        parts_ids: list[tuple[int, int]] = []
        for role, source in parties:
            paire = (self.role(role), self.quantite_date(source) if est_date(source) else self.notion(source))
            if paire not in vues:
                vues.add(paire)
                parts_ids.append(paire)
        if len(parts_ids) > PARTIES_MAX:
            morceaux = decouper_parties(parts_ids, PARTIES_MAX) if correction_active("decoupe") else [parts_ids]
            if len(morceaux) > 1:
                self.compteurs["evenements_decoupes"] += 1
                for morceau in morceaux:
                    self.evenement_ids(verbe, morceau, nie, doc_node)
                return
            self.compteurs["evenements_tronques"] += 1
            self.noter_refus("événement tronqué : plus de PARTIES_MAX parties de rôles différents", (verbe, len(parts_ids)))
            parts_ids = parts_ids[:PARTIES_MAX]
        self.evenement_ids(verbe, parts_ids, nie, doc_node)

    def evenement_ids(self, verbe: str, parts_ids: list[tuple[int, int]], nie: bool, doc_node: int | None) -> None:
        """Écrit un événement dont les parties sont déjà des ids (au plus `PARTIES_MAX`), sa polarité, sa provenance (voir `evenement`)."""
        if nie:
            parts_ids = parts_ids + [(self.polarite, self.non)]
        try:
            tete = self.notion(verbe)
            alloues = self.base.allocated()
            e = self.base.event(tete, parts_ids)
        except Exception as erreur:
            self.compteurs["erreurs_evenement"] += 1
            self.noter_refus(f"événement : {erreur}", (verbe, [(self.base.name(r), self.base.name(p)) for r, p in parts_ids]))
            return
        self.compteurs["evenements"] += 1
        if nie:
            self.compteurs["evenements_nies"] += 1
        if self.base.allocated() != alloues:   # un événement déjà vu ne crée aucun id : seul `event` alloue ici (ses parties sont internées avant)
            self.evenements_distincts += 1
        if doc_node is not None:
            self.base.add_provenance(e, doc_node)

    def rapport(self) -> dict:
        """Les compteurs de l'écriture. Avec l'écriture par lots nommés, `notions_internees` et `roles` (la taille des caches de mots et
        de rôles de l'écrivain, que takalaya tient désormais) valent `None` : `notion_count` (le rapport de `main`) les remplace."""
        return {**self.compteurs, "evenements_distincts": self.evenements_distincts,
                "notions_internees": None if self.nommee else len(self.notions), "roles": None if self.nommee else len(self.roles),
                "refus_par_motif": self.refus,
                "exemples_documents_en_erreur": self.__dict__.get("exemples_erreurs", [])}


VERBES_DU_LIEU_NOMME = frozenset({"bear", "die", "bury"})   # leur `lieu` est lu comme lieu de naissance, de mort, de sépulture (le banc)


def lieu_plausible(source: str, mots: list[Mot]) -> bool:
    """La partie `lieu` d'un verbe de naissance, de mort ou de sépulture est-elle un lieu nommé ? (`regles.lieux._est_lieu` sur le mot.)

    À quoi ça sert : l'extracteur fait de tout complément « in / at » un `lieu` ; sur 87 lieux de mort « écrit faux » du banc (26 octobre
    2026), 22 étaient « age » (« died at the age of 53 »), d'autres « car crash », « home », « same city », « evening ».
    Exemple : « age » (NOUN) → faux ; « dundee » (PROPN) → vrai ; « northwestern syria » (NOUN qui finit par un lieu connu) → vrai.
    Ce qu'elle fait : retrouve le mot de base `source` dans la phrase et lui applique `_est_lieu` ; un mot introuvable est gardé.
    """
    from ingestion.regles.lieux import _est_lieu
    mot = next((m for m in mots if m.base == source), None)
    return mot is None or _est_lieu(mot)


def decouper_parties(parts_ids: list[tuple[int, int]], parties_max: int) -> list[list[tuple[int, int]]]:
    """Un événement de plus de `parties_max` parties → plusieurs événements qui gardent chacun les parties uniques et une tranche de la liste.

    À quoi ça sert : « Time Bandits … starring Sean Connery, John Cleese, Shelley Duvall, Ralph Richardson, Katherine Helmond, Ian Holm,
    Michael Palin, Peter Vaughan, David Warner » donne `star{patient: ×9, …}` ; tronqué à 8 parties, les derniers acteurs étaient perdus
    (500 événements tronqués sur 2wiki-contextes le 26 octobre 2026).
    Exemple : [(agent, film), (patient, a), …, (patient, i)] (10 parties, 9 « patient ») avec 8 → [[(agent, film), (patient, a…g)],
    [(agent, film), (patient, h), (patient, i)]].
    Ce qu'elle fait : le rôle le plus répété est la liste ; les autres parties sont gardées dans chaque morceau ; la liste est coupée en
    tranches de `parties_max − (autres parties)`. S'il n'y a pas de place (les autres parties remplissent déjà l'événement), rend
    l'événement entier dans une liste d'un seul élément (l'appelant tronque et le compte).
    """
    roles = Counter(r for r, _ in parts_ids)
    role_liste, _ = roles.most_common(1)[0]
    autres = [p for p in parts_ids if p[0] != role_liste]
    liste = [p for p in parts_ids if p[0] == role_liste]
    place = parties_max - len(autres)
    if place < 1:
        return [parts_ids]
    return [autres + liste[i:i + place] for i in range(0, len(liste), place)]


def ingerer(base, documents: Iterable[list[Mot]], titres: list[str] | None, groupes_connus: set[str]) -> dict:
    """Passe 2 : tous les documents dans la base. Rend le rapport de l'ingestion."""
    ing = Ingestion(base, groupes_connus)
    n = -1
    for n, mots in enumerate(documents):
        ing.document(mots, titres[n] if titres and n < len(titres) else None)
        if n % 20_000 == 0 and n:
            print(f"      {n:,} documents, {ing.compteurs['evenements']:,} événements", file=sys.stderr)
    return {**ing.rapport(), "documents": n + 1}


# ─────────────────── 3 bis. les deux passes sur plusieurs cœurs ───────────────────
#
# L'ingestion séquentielle tient sur UN cœur Python : 10 min pour Wikipédia simplifié, ~5 h estimées pour Wikipédia anglais, alors que
# la machine en a 80. Le coût est dans le calcul des opérations (`operations_du_document`), pas dans l'écriture takalaya (en Rust).
# Donc : N processus ouvriers lisent chacun une tranche de documents consécutifs d'une part (au plus 1 000 documents et 200 000 mots,
# `taches_d_ingestion` ; jusqu'au 28 octobre 2026, une part entière : les titres `titres[n]` restent alignés, le nombre de documents et
# de mots de chaque part étant compté à la passe 1) et rendent, par document, la liste de ses opérations ; le processus principal,
# seul, les écrit dans l'ordre des tranches, donc des parts et des documents — exactement l'ordre de la version séquentielle, donc les
# mêmes ids. Les tâches sont soumises par fenêtre (`TACHES_EN_VOL_PAR_PROCESSUS` par ouvrier) : sans fenêtre, `Pool.imap`
# laisse les ouvriers prendre de l'avance sans limite et les opérations de toutes les parts s'empilent dans la mémoire du principal
# quand l'écrivain est plus lent qu'eux.

TACHES_EN_VOL_PAR_PROCESSUS = 2
_CONTEXTE_INGESTION: dict = {}


def _memoire_pic_mo() -> float:
    """Le pic de mémoire résidente du processus courant (VmHWM de /proc/self/status), en mégaoctets ; 0 si indisponible."""
    try:
        for ligne in open("/proc/self/status"):
            if ligne.startswith("VmHWM:"):
                return int(ligne.split()[1]) / 1024
    except OSError:
        pass
    return 0.0


def _memoire_residente_mo() -> float:
    """La mémoire résidente du processus courant à l'instant (VmRSS de /proc/self/status), en mégaoctets ; 0 si indisponible."""
    try:
        for ligne in open("/proc/self/status"):
            if ligne.startswith("VmRSS:"):
                return int(ligne.split()[1]) / 1024
    except OSError:
        pass
    return 0.0


def _resultats_en_ordre(pool, fonction, taches: list, en_vol: int) -> Iterator:
    """Exécute `fonction` sur chaque tâche dans le bassin et rend les résultats DANS L'ORDRE des tâches, au plus `en_vol` soumises d'avance.

    Exemple : 512 parts, 6 processus, `en_vol` 12 : les tâches 0 à 11 sont soumises ; dès que le résultat de la part 0 est rendu, la
    part 12 est soumise ; le principal ne détient jamais plus de 12 résultats ou tâches en attente.
    Ce qu'elle fait : une file d'`AsyncResult` ; on attend le plus ancien, on soumet le suivant, on rend. `Pool.imap` ferait la même
    chose dans l'ordre mais sans borne : il alimente tous les ouvriers d'avance et garde tous les résultats non consommés.
    """
    from collections import deque
    attente: deque = deque()
    suivant = 0
    while suivant < len(taches) and len(attente) < en_vol:
        attente.append(pool.apply_async(fonction, (taches[suivant],)))
        suivant += 1
    while attente:
        resultat = attente.popleft().get()
        if suivant < len(taches):
            attente.append(pool.apply_async(fonction, (taches[suivant],)))
            suivant += 1
        yield resultat


def _travail_groupes(part: str) -> tuple[int, Counter, float, bytes]:
    """Passe 1 d'une part, dans un ouvrier : le nombre de documents, le compteur des groupes candidats, le pic mémoire (Mo), et le nombre
    de mots de chaque document (`array("I")` en octets : de quoi couper la passe 2 en tâches de taille voisine, `taches_d_ingestion`)."""
    from array import array
    compteur: Counter[str] = Counter()
    tailles = array("I")
    for mots in analyse.lire_analyse(Path(part)):
        compteur.update(g.forme() for g in groupes(mots))
        tailles.append(len(mots))
    return len(tailles), compteur, _memoire_pic_mo(), tailles.tobytes()


def compter_groupes_parallele(dossier_parts: Path, seuil: int, processus: int,
                              parts_max: int | None = None, parts_debut: int = 0, tailles: list | None = None) -> tuple[set[str], list[int], float]:
    """Passe 1 sur plusieurs cœurs : les groupes retenus, le nombre de documents de chaque part, le pic mémoire d'un ouvrier (Mo).

    Exemple : sur les 512 parts des contextes de 2Wiki, 6 processus, rend les mêmes 64 750 groupes que `compter_groupes`, et
    `[107, 108, …]` : la part 0 a 107 documents — c'est ce qui permet à la passe 2 de donner à chaque part ses titres.
    Ce qu'elle fait : un compteur par part dans les ouvriers (`_travail_groupes`), sommés dans le principal — la somme ne dépend pas
    de l'ordre ; le seuil et `forme_utile` s'appliquent sur la somme, comme dans `compter_groupes` (un groupe vu une fois dans chacune
    de 300 parts compte 300). Avec `tailles` (une liste), y ajoute pour chaque part le nombre de mots de chacun de ses documents
    (`array("I")`).
    """
    import multiprocessing as mp
    from array import array
    parts = parts_a_lire(dossier_parts, parts_max, parts_debut)
    compteur: Counter[str] = Counter()
    documents_par_part: list[int] = []
    pic = 0.0
    with mp.Pool(processus) as pool:
        for n, partiel, memoire, tailles_part in _resultats_en_ordre(pool, _travail_groupes, [str(p) for p in parts],
                                                                     TACHES_EN_VOL_PAR_PROCESSUS * processus):
            documents_par_part.append(n)
            if tailles is not None:
                tailles.append(array("I", tailles_part))
            compteur.update(partiel)
            pic = max(pic, memoire)
    return {forme for forme, n in compteur.items() if n >= seuil and forme_utile(forme)}, documents_par_part, pic


def fixer_l_ecrivain_numa():
    """Fixe le processus courant (l'écrivain unique de la passe 2) et ses nouvelles allocations sur le nœud NUMA 0
    (`cortex.execution.fixer_noeud`) ; rend son affinité d'avant (pour `liberer_numa`), ou None si rien n'est fait (une machine à un nœud,
    ou `CORTEX_SANS_NUMA=1`).

    À quoi ça sert : le noyau déplace l'écrivain d'un nœud à l'autre ; ses pages (la base en mémoire) finissent pour une part sur l'autre
    nœud, où une lecture coûte +27 à +34 % (second audit d'optimisation §1.3, mesuré sur `load` et `links_typed`). La base produite ne
    change pas : seul l'endroit où le processus tourne et où vont ses pages change. Les ouvriers, eux, reprennent les fils d'avant
    (`liberer_numa` dans `_init_operations`)."""
    import os
    from cortex import execution
    if len(execution.noeuds()) < 2 or os.environ.get("CORTEX_SANS_NUMA") == "1":
        return None
    avant = os.sched_getaffinity(0)
    try:
        execution.fixer_noeud(0, "preferer")
    except (OSError, ValueError):
        os.sched_setaffinity(0, avant)
        return None
    _AFFINITE_AVANT_ECRIVAIN["fils"] = avant
    return avant


_AFFINITE_AVANT_ECRIVAIN: dict = {}   # les fils de l'écrivain avant `fixer_l_ecrivain_numa` ; hérités par fork, les ouvriers les reprennent


def liberer_numa(affinite=None) -> None:
    """Rend au processus courant les fils qu'avait l'écrivain avant d'être fixé (`affinite`, sinon ceux notés par `fixer_l_ecrivain_numa`)
    et la politique mémoire par défaut. Ne fait rien si l'écrivain n'a pas été fixé (un `taskset` de l'utilisateur reste respecté)."""
    import os
    affinite = affinite or _AFFINITE_AVANT_ECRIVAIN.get("fils")
    if affinite is None:
        return
    from cortex import execution
    try:
        os.sched_setaffinity(0, affinite)
        execution.poser_politique_memoire(None, "defaut")
    except OSError:
        pass


def _init_operations(groupes_connus: set[str], noms_a_chiffres: set[str] | None = None, cles_partagees: set[str] | None = None,
                     ids_fixes: tuple[int, int, int] | None = None) -> None:
    """Prépare un ouvrier de la passe 2 : les règles inscrites, l'index des groupes connus, les titres à chiffres (`comptage.NOMS_A_CHIFFRES`,
    pour `forme_utile`), les formes courtes partagées (`entites.CLES_PARTAGEES`, pour la clé d'article) — une fois par processus, pas par part.
    Avec `ids_fixes` (`Ingestion.ids_fixes`, l'écriture par lots nommés), l'ouvrier rend des lots nommés (`operations_nommees`) au lieu des
    opérations de Cortex.
    L'ouvrier hérite par `fork` de l'écrivain fixé sur le nœud 0 (`fixer_l_ecrivain_numa`) : il reprend toute la machine (`liberer_numa`)."""
    liberer_numa()
    if noms_a_chiffres:
        declarer_noms_a_chiffres(noms_a_chiffres)
    if cles_partagees and cles_partagees is not CLES_PARTAGEES:   # par fork, c'est le même objet : le vider le perdrait
        nouvelles = set(cles_partagees)
        CLES_PARTAGEES.clear()
        CLES_PARTAGEES.update(nouvelles)
    charger_regles()
    connus, index = index_groupes(groupes_connus)
    _CONTEXTE_INGESTION.update(groupes_connus=connus, lg_max=index["lg_max"], ids_fixes=ids_fixes)


DOCUMENTS_EN_ERREUR_MAX = 20   # exemples gardés dans le rapport


def operations_sures(mots: list[Mot], titre: str | None, groupes_connus: set[str], lg_max: int = 0) -> list[tuple]:
    """`operations_du_document`, mais un document qui fait planter une règle ne fait pas planter l'ingestion : il rend une seule opération
    `("erreur_document", titre, message)`, comptée par `Ingestion.appliquer` (`documents_en_erreur`, et les premiers exemples dans le
    rapport) — ses faits sont perdus, mais visiblement.

    À quoi ça sert : le 26 octobre 2026, un titre qui n'est qu'une parenthèse (« (Otto) ») faisait lever `IndexError` à
    `entites.nom_de_famille_du_titre` ; l'exception d'un seul document tuait l'ouvrier, `Pool.imap` attendait sans fin, et la passe du
    lecteur sur 2wiki-tout est restée figée 98 min. Exemple : `operations_sures(mots, "(Otto)", …)` → les opérations du document, ou
    `[("erreur_document", "(Otto)", "IndexError: list index out of range")]`.
    """
    try:
        return operations_du_document(mots, titre, groupes_connus, lg_max)
    except Exception as erreur:   # noqa: BLE001 — tout plantage d'une règle sur un document est compté, jamais silencieux
        return [("erreur_document", titre, f"{type(erreur).__name__}: {erreur}")]


def documents_de_la_tranche(part: Path, debut: int, fin: int | None) -> Iterator[list[Mot]]:
    """Les documents `debut` … `fin − 1` d'une part (tous à partir de `debut` si `fin` est None) ; les lignes d'avant sont sautées sans être
    décodées, la lecture s'arrête à `fin`. Exemple : `documents_de_la_tranche(part0003.gz, 1000, 2000)` → les documents 1000 à 1999."""
    import gzip
    from cortex.parts_binaires import chemin_binaire_valide, lire_binaire
    binaire = chemin_binaire_valide(Path(part))
    if binaire is not None:   # la forme binaire de la part (cortex.parts_binaires) : seuls les blocs de la tranche sont lus
        yield from lire_binaire(binaire, debut, fin)
        return
    with gzip.open(part, "rt", encoding="utf-8") as f:
        for n, ligne in enumerate(f):
            if fin is not None and n >= fin:
                return
            if n >= debut:
                yield analyse._decoder(ligne)


def _travail_operations(tache: tuple) -> tuple[bytes, float]:
    """Passe 2 d'une tranche de documents d'une part, dans un ouvrier : les opérations de chacun de ses documents (dans l'ordre), en octets
    (pickle), et le pic mémoire (Mo).

    La tâche : (part, titres de la tranche, corpus ou None, décalage en octets de la première ligne de la tranche ou None[, premier document,
    fin]) ; sans les deux derniers, la part entière. Avec le corpus, chaque document a son texte brut dans
    `_CONTEXTE_INGESTION["texte_en_cours"]` (la ponctuation que l'analyse a perdue : `lieux_par_la_parenthese_brute`).
    Les opérations reviennent picklées : le principal garde en attente des octets (environ 4 fois moins que les tuples Python) et ne les
    décode qu'au moment de les écrire (`ingerer_parallele`)."""
    import pickle
    part, titres_part, corpus, decalage = tache[:4]
    debut, fin = (tache[4], tache[5]) if len(tache) >= 6 else (0, None)
    c = _CONTEXTE_INGESTION
    c["part_en_cours"] = part   # la règle du lecteur appris y lit le fichier de prédictions de cette part (regles/lecteur_appris.py)
    ids_fixes = c.get("ids_fixes")
    resultats: list[list[tuple]] = []
    lots = lots_nommes_vides() if ids_fixes is not None else None
    fichier = open(corpus, "rb") if corpus else None
    try:
        if fichier is not None:
            fichier.seek(decalage)
        for n, mots in enumerate(documents_de_la_tranche(Path(part), debut, fin)):
            titre = titres_part[n] if n < len(titres_part) else None
            c["texte_en_cours"] = fichier.readline().decode("utf-8", "replace").rstrip("\n") if fichier is not None else None
            operations = operations_sures(mots, titre, c["groupes_connus"], c["lg_max"])
            if lots is None:
                resultats.append(operations)
            else:
                operations_nommees(operations, titre, ids_fixes, lots)
    finally:
        c["texte_en_cours"] = None
        if fichier is not None:
            fichier.close()
    return pickle.dumps(resultats if lots is None else lots, protocol=pickle.HIGHEST_PROTOCOL), _memoire_pic_mo()


DOCUMENTS_PAR_TACHE = 1000   # une tâche de la passe 2 : au plus 1 000 documents…
MOTS_PAR_TACHE = 200_000     # … et au plus 200 000 mots (un article long de Wikipédia en a 4 500 : 44 articles), au moins un document


def tranches_d_une_part(tailles: list[int] | None, n_documents: int, documents_max: int | None = None,
                        mots_max: int | None = None) -> list[tuple[int, int]]:
    """Les tranches (début, fin) de documents consécutifs d'une part : au plus `documents_max` documents et `mots_max` mots chacune.

    À quoi ça sert : une tâche par part entière (1 763 à 23 449 articles de Wikipédia) faisait attendre l'écrivain sur la part la plus
    longue et montait l'ouvrier à 2,8 Go ; la part 0 de Wikipédia (1 763 articles longs, 4 500 mots en moyenne) occupait un ouvrier ~20 min.
    Exemple : tailles [100, 150_000, 80_000, 10] → [(0, 2), (2, 4)] ; sans tailles (`None`), 2 500 documents → [(0, 1000), (1000, 2000),
    (2000, 2500)].
    """
    documents_max, mots_max = documents_max or DOCUMENTS_PAR_TACHE, mots_max or MOTS_PAR_TACHE   # lus à l'appel : un essai peut les changer
    if tailles is None:
        return [(d, min(d + documents_max, n_documents)) for d in range(0, n_documents, documents_max)] or [(0, 0)]
    tranches: list[tuple[int, int]] = []
    debut, mots = 0, 0
    for n, t in enumerate(tailles):
        if n > debut and (n - debut >= documents_max or mots + t > mots_max):
            tranches.append((debut, n))
            debut, mots = n, 0
        mots += t
    tranches.append((debut, len(tailles)))
    return tranches


def decalages_des_parts(corpus: Path, documents_par_part: list[int], premiere_ligne: int = 0) -> list[int]:
    """Le décalage en octets, dans le fichier du corpus, de la première ligne de chaque part (un document par ligne, dans l'ordre des parts).

    Exemple : un corpus de 5 lignes de 10 octets, parts de [2, 3] documents → [0, 20] ; avec `premiere_ligne` 1 (`--parts-debut`) → [10, 30].
    Ce qu'elle fait : une lecture du fichier ligne à ligne, en binaire."""
    decalages: list[int] = []
    bornes = []
    total = premiere_ligne
    for n in documents_par_part:
        bornes.append(total)
        total += n
    with open(corpus, "rb") as f:
        ligne, position = 0, 0
        for borne in bornes:
            while ligne < borne:
                lue = f.readline()
                if not lue:
                    break
                position += len(lue)
                ligne += 1
            decalages.append(position)
    return decalages


def ingerer_parallele(base, dossier_parts: Path, titres: list[str] | None, groupes_connus: set[str], documents_par_part: list[int],
                      processus: int, parts_max: int | None = None, parts_debut: int = 0, corpus: Path | None = None,
                      decalages: list[int] | None = None, tailles: list | None = None, documents_max: int | None = None,
                      mots_max: int | None = None) -> dict:
    """Passe 2 sur plusieurs cœurs : les ouvriers calculent les opérations, le principal les écrit. Rend le rapport (+ `memoire_ouvrier_mo`).

    `titres` commence au premier document de la première part lue : avec `parts_debut` K, l'appelant passe `titres[d_K:]` (voir
    `comptes_par_part`).

    Exemple : `ingerer_parallele(base, data/analyse/2wiki-contextes, titres, groupes, [107, 108, …], 6)` donne la même base que
    `ingerer(base, documents_analyses(...), titres, groupes)` — mêmes comptes et mêmes ids, le fichier `.rkyv` sauvé est identique octet
    pour octet.
    Ce qu'elle fait : chaque part est coupée en tranches de documents consécutifs (`tranches_d_une_part` : au plus `documents_max`
    documents et `mots_max` mots, d'après `tailles`, le nombre de mots par document compté à la passe 1 ; sans `tailles`, par
    `documents_max` seulement) ; la tranche (k, a, b) reçoit les titres `titres[d_k + a : d_k + b]` où `d_k` est la somme des documents
    des parts précédentes (`documents_par_part`, compté à la passe 1), et, avec `corpus`, le décalage en octets de sa première ligne
    (`decalages` : un par tranche, dans l'ordre, `decalages_des_parts` sur les tailles des tranches) ; les résultats reviennent dans
    l'ordre des tranches (`_resultats_en_ordre`), donc des parts puis des documents, et `Ingestion.appliquer` écrit chaque document dans
    l'ordre. Avec un seul processus demandé, la version séquentielle est appelée.
    """
    import multiprocessing as mp
    parts = parts_a_lire(dossier_parts, parts_max, parts_debut)
    if len(documents_par_part) != len(parts):
        raise ValueError(f"{len(documents_par_part)} comptes de documents pour {len(parts)} parts")
    if processus <= 1:
        return ingerer(base, documents_analyses(dossier_parts, parts_max, parts_debut), titres, groupes_connus)
    ing = Ingestion(base, groupes_connus)
    bornes = taches_d_ingestion(documents_par_part, tailles, documents_max, mots_max)
    if corpus is not None and decalages is not None and len(decalages) != len(bornes):
        raise ValueError(f"{len(decalages)} décalages pour {len(bornes)} tranches (decalages_des_parts sur tailles_des_tranches)")
    taches = []
    debut_part = [sum(documents_par_part[:k]) for k in range(len(parts))]
    for i, (k, a, b) in enumerate(bornes):
        titres_tranche = titres[debut_part[k] + a:debut_part[k] + b] if titres else []
        texte = (str(corpus), decalages[i]) if corpus is not None and decalages is not None else (None, None)   # le texte brut (la ponctuation)
        taches.append((str(parts[k]), titres_tranche, *texte, a, b))
    affinite = fixer_l_ecrivain_numa()   # l'écrivain et la base sur le nœud 0 pendant la passe ; rendu à la fin
    try:
        resultat = _ecrire_en_parallele(ing, taches, processus, groupes_connus)
    finally:
        if affinite is not None:
            liberer_numa(affinite)
            _AFFINITE_AVANT_ECRIVAIN.clear()
    ecrits, pic = resultat
    rapport = ing.rapport()
    rapport["documents"] = ecrits
    rapport["memoire_ouvrier_mo"] = round(pic)
    rapport["duree_decodage_s"], rapport["duree_ecriture_s"] = (round(t, 2) for t in ing.temps_ecrivain)
    rapport["ecriture"] = "write_batch" if ing.nommee else "par_lots" if ing.par_lots else "un_a_un"
    return rapport


def _ecrire_en_parallele(ing: "Ingestion", taches: list, processus: int, groupes_connus: set[str]) -> tuple[int, float]:
    """Le cœur de `ingerer_parallele` : les ouvriers calculent les tâches, l'écrivain (ce processus) écrit chaque document dans l'ordre.
    Rend (documents écrits, pic mémoire d'un ouvrier en Mo)."""
    import multiprocessing as mp
    import pickle
    pic = 0.0
    ecrits = 0
    from cortex import execution
    # `pool_fork` : ramasse-miettes gelé avant le fork (les ouvriers ne recopient pas les pages du principal qu'ils ne font que lire) et
    # un fil de calcul par ouvrier (second audit §1.8) ; les opérations ne changent pas
    from concurrent.futures import ThreadPoolExecutor
    ids_fixes = ing.ids_fixes() if ing.nommee else None   # l'écriture par lots nommés : les ouvriers construisent les lots
    temps = ing.temps_ecrivain   # (décodage des paquets, écriture) en secondes de mur : le rapport, `duree_decodage_s` et `duree_ecriture_s`
    # l'écriture par lots nommés se fait dans un fil à part, une tâche à la fois, dans l'ordre : `write_batch` relâche le GIL pendant
    # qu'il écrit, et le fil principal décode (`pickle.loads`) la tâche suivante pendant ce temps (rapport d'écriture §8.4)
    with execution.pool_fork(processus, initializer=_init_operations,
                             initargs=(groupes_connus, NOMS_A_CHIFFRES, CLES_PARTAGEES, ids_fixes)) as pool, \
            ThreadPoolExecutor(1, thread_name_prefix="ecrivain") as fil_ecrivain:
        en_cours = None
        for (paquet, memoire), (_, titres_part, *_) in zip(
                _resultats_en_ordre(pool, _travail_operations, taches, TACHES_EN_VOL_PAR_PROCESSUS * processus), taches):
            pic = max(pic, memoire)
            t0 = time.perf_counter()
            operations_part = pickle.loads(paquet)
            del paquet
            t1 = time.perf_counter()
            temps[0] += t1 - t0
            if ids_fixes is not None:
                avant = ecrits
                if en_cours is not None:
                    ecrits += en_cours.result()   # la tâche précédente écrite (une erreur s'y lève ici)
                en_cours = fil_ecrivain.submit(ing.ecrire_nommees, operations_part)
                if ecrits // 20_000 != avant // 20_000:
                    print(f"      {ecrits:,} documents, {ing.compteurs['evenements']:,} événements", file=sys.stderr)
                continue
            for n, operations in enumerate(operations_part):
                ing.appliquer(operations, titres_part[n] if n < len(titres_part) else None)
                ecrits += 1
                if ecrits % 20_000 == 0:
                    print(f"      {ecrits:,} documents, {ing.compteurs['evenements']:,} événements", file=sys.stderr)
            temps[1] += time.perf_counter() - t1
        if en_cours is not None:
            ecrits += en_cours.result()
    return ecrits, pic


def taches_d_ingestion(documents_par_part: list[int], tailles: list | None = None, documents_max: int | None = None,
                       mots_max: int | None = None) -> list[tuple[int, int, int]]:
    """Les tâches de la passe 2, dans l'ordre d'écriture : (rang de la part, premier document, fin) — `tranches_d_une_part` pour chaque part.
    Exemple : parts de [3, 2] documents, `documents_max` 2 → [(0, 0, 2), (0, 2, 3), (1, 0, 2)]."""
    return [(k, a, b) for k, n in enumerate(documents_par_part)
            for a, b in tranches_d_une_part(list(tailles[k]) if tailles is not None else None, n, documents_max, mots_max)]


def tailles_des_tranches(taches: list[tuple[int, int, int]]) -> list[int]:
    """Le nombre de documents de chaque tâche, pour `decalages_des_parts` (une tâche = des lignes consécutives du corpus).
    Exemple : [(0, 0, 2), (0, 2, 3), (1, 0, 2)] → [2, 1, 2]."""
    return [b - a for _, a, b in taches]


COUT_OUVRIER_GO = 0.4          # la mémoire propre (PSS) d'un ouvrier de la passe 2 : 0,21 à 0,26 Go mesurés sur Wikipédia (×2 de marge)
PROCESSUS_INGESTION_MAX = 40   # au-delà, rien de mesuré : 4 parts de Wikipédia, passe 2 en 89 s à 40 ouvriers, 106 s à 64 (28 octobre 2026)
PRINCIPAL_PAR_GO_D_ANALYSE = 15.0   # le pic du principal ≈ 15 × la taille gzip des parts lues (mesuré, voir `memoire_principal_estimee_go`)
MARGE_LIBRE_GO = 10.0          # la mémoire laissée libre aux autres programmes de la machine


def memoire_principal_estimee_go(parts: list[Path]) -> float:
    """Le pic de mémoire attendu du processus principal (la base en mémoire, le tampon de `save`, les titres) pour ces parts d'analyse.

    Mesuré sur trois bases (rapports `memoire_principal_pic_mo`) : 2wiki-contextes 73 Mo de parts → 1,1 Go (×15) ; 2wiki-tout 421 Mo →
    4,8 Go (×11) ; wikipedia-00 (24 parts, 1,27 Go) → 18,8 Go (×15). Exemple : 8 parts de Wikipédia (≈ 430 Mo) → 6,4 Go."""
    return PRINCIPAL_PAR_GO_D_ANALYSE * sum(p.stat().st_size for p in parts if p.exists()) / 1e9


def processus_pour_ingestion(demande: int | None = None, cout_go: float | None = None, marge_go: float | None = None,
                             principal_go: float = 0.0) -> int:
    """Combien de processus ouvriers pour l'ingestion : un par cœur physique (`PROCESSUS_INGESTION_MAX`, 40 ; et au plus les fils de la
    machine moins deux), plafonnés par la mémoire disponible, moins ce que le principal va prendre et une marge.

    Exemple : 80 fils, 30 Go disponibles, principal estimé à 6,4 Go, marge 10 Go → min(40, 78, (30 − 10 − 6,4) / 0,4) = 34 processus.
    Ce qu'elle fait : `cout_go` est la mémoire propre d'un ouvrier (`COUT_OUVRIER_GO` : PSS de 0,21 à 0,26 Go mesurée sur Wikipédia avec
    des tâches de 200 000 mots au plus, `taches_d_ingestion`) ; l'ancien coût, 0,6 Go mesuré sur 2Wiki avec une tâche par part, aurait lancé
    56 ouvriers sur Wikipédia où chacun montait à 2,8 Go (157 Go). `memoire_libre_go` lit `MemAvailable` : les autres programmes en cours
    sont déjà décomptés. Au-delà de 40 : sur 4 parts de Wikipédia, 64 ouvriers ne font pas mieux que 40 (106 s contre 89 s pour la passe 2) ;
    l'écrivain unique y écrit 8,85 M d'opérations en 39 à 42 s.
    """
    import os
    if demande is not None:
        return max(1, demande)
    cout_go = cout_go or COUT_OUVRIER_GO
    marge_go = MARGE_LIBRE_GO if marge_go is None else marge_go
    plafond_cpu = max(1, min(PROCESSUS_INGESTION_MAX, (os.cpu_count() or 2) - 2))
    libre = max(0.0, parallele.memoire_libre_go() - marge_go - principal_go)
    return max(1, min(plafond_cpu, int(libre / cout_go)))


def echantillon_lisible(base, mots: list[str], limite: int = 15) -> str:
    """Quelques notions avec leurs liens les plus forts et leurs composés, en clair : le « to_text est lisible » de la phase 3."""
    lignes = []
    for mot in mots:
        node_id = base.id(mot)
        if node_id is None:
            lignes.append(f"{mot}\n  (absent)\n")
            continue
        lignes.append(mot)
        for cible, compte in base.links_all(node_id)[:limite]:
            lignes.append(f"  {base.render(cible):<40} {compte:>8,}")
        agent = base.vocabulary_id("agent")
        occurrences = base.occurrences(node_id, agent)[:5]
        for e in occurrences:
            lignes.append(f"  = {base.render(e)}  ×{base.compound_count(e)}")
        lignes.append("")
    return "\n".join(lignes)


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--source", choices=list(SOURCES), default="simple")
    p.add_argument("--limite", type=int, default=None, help="n'exporter que les N premiers articles (essai)")
    p.add_argument("--processus", type=int, default=None, help="processus spaCy (défaut : selon la mémoire)")
    p.add_argument("--processus-ingestion", type=int, default=None,
                   help="processus ouvriers pour les deux passes d'ingestion (défaut : selon les cœurs et la mémoire ; 1 = séquentiel)")
    p.add_argument("--seuil-groupe", type=int, default=None, help="récurrence minimale d'un groupe nominal (défaut : selon la source)")
    p.add_argument("--sortie", type=Path, default=None, help="le fichier .rkyv (défaut : data/takalaya/<source>.rkyv)")
    p.add_argument("--analyse-seulement", action="store_true", help="s'arrêter après les parts d'analyse, sans rien ingérer")
    p.add_argument("--parts-max", type=int, default=None,
                   help="n'ingérer que les N premières parts d'analyse (= les premiers documents du corpus) ; avec --sortie pour nommer la base")
    p.add_argument("--parts-debut", type=int, default=0,
                   help="avec --parts-max N : ingérer les parts K..K+N−1 (titres alignés par le cache comptes.json du dossier des parts)")
    args = p.parse_args(argv)

    import takalaya

    spec = SOURCES[args.source]
    suffixe = f"_{args.limite}" if args.limite else ""
    nom = f"{args.source}{suffixe}"
    corpus_texte = DONNEES / "corpus" / f"{nom}.txt"
    titres_fichier = DONNEES / "corpus" / f"{nom}.titres.txt"
    dossier_parts = DONNEES / "analyse" / nom
    sortie = args.sortie or DONNEES / "takalaya" / f"{nom}.rkyv"
    seuil_groupe = args.seuil_groupe or spec["seuil_groupe"]

    print(f"\n╭─ Phase 3 — {nom} → takalaya")
    debut_total = time.time()
    # 1. exporter
    if corpus_texte.exists() and titres_fichier.exists():
        print(f"│  corpus     déjà exporté : {corpus_texte}")
    else:
        t0 = time.time()
        if "json" in spec:
            n = exporter_contextes_2wiki(spec["json"], corpus_texte, titres_fichier, args.limite)
        elif "jsonl_musique" in spec:
            n = exporter_paragraphes_musique(spec["jsonl_musique"], corpus_texte, titres_fichier, args.limite)
        elif "corpus_ecrit_par" in spec:
            raise SystemExit(f"{corpus_texte} manque : il s'écrit avec poc/{spec['corpus_ecrit_par']}")
        else:
            n = exporter_corpus(spec["parquet"], corpus_texte, titres_fichier, args.limite)
        print(f"│  corpus     {n:,} articles exportés en {time.time() - t0:.0f} s → {corpus_texte}")
    # 2. analyser (spaCy, en parallèle, repris)
    t0 = time.time()
    processus = parallele.processus_pour_analyse(args.processus)
    deja = len(parallele.parts_analysees(dossier_parts))
    if deja >= parallele.PARTS_ANALYSE:
        # tout est là : ne pas ouvrir un bassin d'ouvriers (chacun chargerait spaCy, 1,2 Go et 10 s) pour ne rien faire
        print(f"│  analyse    {deja} parts déjà là, rien à analyser")
    else:
        print(f"│  analyse    {processus} processus ; {deja} parts déjà là" if deja else f"│  analyse    {processus} processus")
        parallele.analyser_corpus(corpus_texte, dossier_parts, processus, barre=False)
    duree_analyse = time.time() - t0
    print(f"│  analyse    {len(parallele.parts_analysees(dossier_parts))} parts en {duree_analyse:.0f} s")
    if args.analyse_seulement:
        print(f"╰─ --analyse-seulement : rien n'est ingéré · total {time.time() - debut_total:.0f} s\n")
        return
    # 3. ingérer (les `--parts-max` premières parts seulement si demandé : les premiers documents du corpus, titres alignés)
    t0 = time.time()
    # les titres d'articles qui contiennent un chiffre sont des notions (« 45 Fathers ») : TOUS ceux du corpus, pas seulement ceux des parts
    # lues, pour qu'un objet nommé dans une part et décrit dans une autre soit écrit pareil (`comptage.est_nom_a_chiffres`)
    # (le fichier des titres est lu UNE fois : trois lectures de 6,4 M lignes coûtaient 1,5 Go de chaînes en double sur Wikipédia)
    lignes_titres = titres_fichier.read_text(encoding="utf-8").split("\n")
    declarer_noms_a_chiffres(forme_du_titre(t) for t in lignes_titres if t and any(c.isdigit() for c in t))
    # la clé d'un article homonyme est son titre complet (« fame (1936 film) ») : les formes courtes partagées, sur TOUS les titres du corpus
    # (entites.cle_du_sujet) ; les clés à chiffres sont des notions comme les titres
    tous_les_titres = [t for t in lignes_titres if t]
    cles_partagees = declarer_cles_partagees(tous_les_titres)
    declarer_noms_a_chiffres(cle_du_sujet(t) for t in tous_les_titres if any(c.isdigit() for c in t))
    print(f"│  clés       {cles_partagees:,} formes courtes partagées par plusieurs titres"
          + ("" if correction_active("cle_article") else " (clé d'article coupée : CORTEX_SANS_CORRECTION=cle_article)"))
    parts_max, parts_debut = args.parts_max, args.parts_debut
    processus_ingestion = processus_pour_ingestion(args.processus_ingestion,
                                                   principal_go=memoire_principal_estimee_go(parts_a_lire(dossier_parts, parts_max, parts_debut)))
    # les titres commencent à la ligne d_K = n_0 + … + n_{K−1} : les comptes de documents par part, en cache (comptes.json)
    comptes = comptes_par_part(dossier_parts, processus_ingestion) if parts_debut else []
    decalage_titres = sum(comptes[:parts_debut])
    tailles: list = []   # le nombre de mots de chaque document, par part : la passe 2 coupe ses tâches à ~200 000 mots
    if processus_ingestion > 1:
        groupes_connus, documents_par_part, memoire_groupes = compter_groupes_parallele(dossier_parts, seuil_groupe, processus_ingestion,
                                                                                        parts_max, parts_debut, tailles)
        if comptes and documents_par_part != comptes[parts_debut:parts_debut + len(documents_par_part)]:
            raise RuntimeError(f"les comptes de {dossier_parts / FICHIER_COMPTES} ne correspondent pas aux parts lues : supprimer le cache")
    else:
        groupes_connus, documents_par_part, memoire_groupes = (
            compter_groupes(documents_analyses(dossier_parts, parts_max, parts_debut), seuil_groupe), [], 0.0)
    duree_groupes = time.time() - t0
    print(f"│  groupes    {len(groupes_connus):,} groupes nominaux retenus (seuil {seuil_groupe}) en {duree_groupes:.0f} s "
          f"({processus_ingestion} processus ; {len(parts_a_lire(dossier_parts, parts_max, parts_debut))} parts"
          + (f" à partir de la {parts_debut}, titres à partir de la ligne {decalage_titres:,}" if parts_debut else "")
          + (f", {sum(documents_par_part):,} documents" if documents_par_part else "") + ")")
    titres = lignes_titres[decalage_titres:]
    del lignes_titres
    t0 = time.time()
    base = takalaya.Takalaya(LANGUE_TEXTES, **FAMILLES)
    if processus_ingestion > 1:
        # le texte brut de chaque document, pour la ponctuation que l'analyse a perdue (la parenthèse « (– Saronno, 1355) », PLAN §8.15)
        taches = taches_d_ingestion(documents_par_part, tailles)
        decalages = decalages_des_parts(corpus_texte, tailles_des_tranches(taches), decalage_titres) \
            if corpus_texte.exists() and correction_active("parenthese_brute") else None
        rapport = ingerer_parallele(base, dossier_parts, titres, groupes_connus, documents_par_part, processus_ingestion, parts_max,
                                    parts_debut, corpus_texte if decalages is not None else None, decalages, tailles)
        rapport["taches_ingestion"] = len(taches)
    else:
        rapport = ingerer(base, documents_analyses(dossier_parts, parts_max, parts_debut), titres, groupes_connus)
    duree_ingestion = time.time() - t0
    notions = rapport['notions_internees'] if rapport['notions_internees'] is not None else base.notion_count()
    print(f"│  ingestion  {rapport['evenements']:,} événements ({rapport['evenements_distincts']:,} distincts), "
          f"{rapport['liens']:,} liens, {notions:,} notions, en {duree_ingestion:.0f} s "
          f"({processus_ingestion} processus ; ouvrier au plus {max(memoire_groupes, rapport.get('memoire_ouvrier_mo', 0)):.0f} Mo)")
    from ingestion.consolidation import consolider_si_demande   # une valeur par relation fonctionnelle (§7.4) ; témoin : CORTEX_SANS_CONSOLIDATION=1
    rapport["consolidation"] = consolider_si_demande(base)
    from ingestion.homonymes import separer_si_demande; rapport["homonymes"] = separer_si_demande(base, tous_les_titres)  # noqa: E702  plus d'alias entre deux entités distinctes (§8.8) ; témoin : CORTEX_SANS_HOMONYMES=1
    from ingestion.precisions import preciser_si_demande; rapport["precisions"] = preciser_si_demande(base)  # noqa: E702  liens precise / generalise (§8.8 étape 2) ; témoin : CORTEX_SANS_PRECISIONS=1
    t0 = time.time()
    base.sleep()
    print(f"│  sommeil    PMI calculés en {time.time() - t0:.0f} s")
    sortie.parent.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    base.save(str(sortie))
    taille = sortie.stat().st_size
    print(f"│  sauvée     {taille / 1e6:,.0f} Mo en {time.time() - t0:.0f} s → {sortie}")
    exemple = echantillon_lisible(base, ["cat", "water", "france", "build", "eat", "paris", "einstein"])
    sortie.with_suffix(".txt").write_text(exemple, encoding="utf-8")
    import resource
    rapport.update({
        "source": nom, "articles": len([t for t in titres if t]), "seuil_groupe": seuil_groupe,
        "parts_lues": len(parts_a_lire(dossier_parts, parts_max, parts_debut)), "parts_max": parts_max, "parts_debut": parts_debut,
        "decalage_titres": decalage_titres,
        "groupes_retenus": len(groupes_connus), "notion_count": base.notion_count(),
        "liens_profil": base.global_links_count(), "ids_alloues": base.allocated(),
        # la mémoire du processus principal (celui qui porte la base) : le pic (ru_maxrss) et la résidente à la fin (VmRSS),
        # pour mesurer le coût mémoire par part et décider combien de parts de Wikipédia tiennent dans 62 Go
        "memoire_principal_pic_mo": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024),
        "memoire_principal_fin_mo": round(_memoire_residente_mo()),
        "processus_ingestion": processus_ingestion, "duree_groupes_s": round(duree_groupes),
        "duree_analyse_s": round(duree_analyse), "duree_ingestion_s": round(duree_ingestion),
        "duree_totale_s": round(time.time() - debut_total), "taille_octets": taille,
    })
    sortie.with_suffix(".rapport.json").write_text(json.dumps(rapport, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"╰─ total {time.time() - debut_total:.0f} s · rapport : {sortie.with_suffix('.rapport.json')}\n")
    print(exemple)


if __name__ == "__main__":
    main()
