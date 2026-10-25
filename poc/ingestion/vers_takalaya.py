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
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Iterable, Iterator

RACINE_POC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE_POC))  # pour `cortex` et `jeux`, lancé d'où qu'on veuille

from cortex import analyse, parallele  # noqa: E402
from cortex.comptage import forme_utile  # noqa: E402
from cortex.corpus import nettoyer_balisage  # noqa: E402
from cortex.extraction import Mot, fusionner_groupes, groupes, index_groupes, triplets  # noqa: E402
from ingestion.dates import ROLE_TEMPS, detecter_dates, est_date, liens_de_la_parenthese, regles_dates, valeur_de_date  # noqa: E402
from ingestion.entites import (fusionner_groupes_contigus, fusionner_noms_propres, fusionner_titre, forme_du_titre,  # noqa: E402
                               propager_sujet_relatives, ramener_pronoms, ramener_sujet_au_titre)

ROLE_ALIAS = "alias"   # « charles saunders →alias→ charles joel saunders » : le nom long du sujet de l'article (entites.ramener_sujet_au_titre)

DONNEES = RACINE_POC / "data"
FAMILLES = dict(structure=0, stats=1, nature=2, derived=3)   # le choix de Cortex, une fois pour toutes (D58)
LANGUE_TEXTES = "en"
LANGUE_DOCUMENTS = "doc"                                        # les titres d'articles : une langue à part (D55)
PARTIES_MAX = 8                                                 # au-delà, un événement n'est plus une phrase mais une liste

SOURCES = {
    "simple": {"parquet": DONNEES / "jeux" / "wikipedia-simple" / "20231101.simple", "seuil_groupe": 20},
    "wikipedia": {"parquet": DONNEES / "jeux" / "wikipedia-en" / "20231101.en", "seuil_groupe": 200},
    # Les paragraphes fournis avec les questions de 2Wiki (dev) : le corpus qui contient, par construction, les faits demandés.
    # Il sert à mesurer l'EXTRACTEUR seul (phase 4), indépendamment de ce que Wikipédia simplifié couvre.
    "2wiki-contextes": {"json": DONNEES / "jeux" / "2wiki" / "dev.json", "seuil_groupe": 3},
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


def exporter_contextes_2wiki(fichier_json: Path, corpus_texte: Path, titres: Path, limite: int | None = None) -> int:
    """Les paragraphes de contexte des questions de 2Wiki deviennent un corpus : un paragraphe par ligne, son titre à côté.

    Exemple : la question « Who is the mother of the director of film Polish-Russian War (Film)? » apporte dix paragraphes, dont
    « Xawery Żuławski (born 22 December 1971 in Warsaw) is a Polish film director. … He is the son of actress Małgorzata Braunek
    and director Andrzej Żuławski. », sous le titre « Xawery Żuławski ».
    Ce qu'elle fait : parcourt les questions, chaque paragraphe de `context` (un titre, une liste de phrases) ; un même titre n'est
    écrit qu'une fois (les paragraphes se répètent d'une question à l'autre) ; écriture atomique comme `exporter_corpus`.
    """
    corpus_texte.parent.mkdir(parents=True, exist_ok=True)
    provisoire_c, provisoire_t = corpus_texte.with_suffix(".partiel"), titres.with_suffix(".partiel")
    with open(fichier_json, encoding="utf-8") as f:
        questions = json.load(f)
    vus: set[str] = set()
    n = 0
    with open(provisoire_c, "w", encoding="utf-8") as fc, open(provisoire_t, "w", encoding="utf-8") as ft:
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
    provisoire_c.replace(corpus_texte)
    provisoire_t.replace(titres)
    return n


# ─────────────────────────────── 3. ingérer ────────────────────────────────

def documents_analyses(dossier_parts: Path) -> Iterator[list[Mot]]:
    """Relit les documents analysés, part après part, dans l'ordre du corpus."""
    for part in parallele.parts_analysees(dossier_parts):
        yield from analyse.lire_analyse(part)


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
        self.non = base.vocabulary_id("non")
        self.polarite = base.vocabulary_id("polarité")
        self.evenements_distincts: set[int] = set()
        self.compteurs: Counter[str] = Counter()
        self.unite_date = base.intern("date")
        self.dates_cache: dict[str, int] = {}

    def quantite_date(self, base_date: str) -> int:
        """La quantité takalaya d'une date : `date{valeur: 18991206}`, hash-consée (la même date → le même id), en cache."""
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
        except Exception:
            self.compteurs["erreurs_lien"] += 1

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

        Ce qu'elle fait : fusionne les groupes connus ; extrait les triplets ; regroupe par gouverneur verbe ceux dont le
        gouverneur est un verbe (un événement par verbe et par polarité) ; écrit les autres en liens de profil ; chaque
        événement reçoit la provenance du document.
        """
        mots = detecter_dates(mots)                                        # les dates d'abord (ingestion/dates.py) : « may » d'une date
        mots = ramener_pronoms(fusionner_titre(fusionner_noms_propres(mots), titre), titre)  # puis les entités (entites.py)
        mots, alias = ramener_sujet_au_titre(mots, titre)                  # le sujet de la première phrase est l'article
        if self.groupes_connus:
            mots = fusionner_groupes_contigus(mots, self.groupes_connus, self.lg_max)
        mots = propager_sujet_relatives(mots)                              # « X is a film directed by Y » : X est le patient de direct
        if alias and titre and forme_utile(alias):
            self.lien(forme_du_titre(titre), ROLE_ALIAS, alias)                 # « charles saunders →alias→ charles joel saunders »
        # les dates : des liens explicites (naissance, mort, publication, temps) vers leur porteur, en quantités
        for date, role, porteur in regles_dates(mots):
            if forme_utile(porteur) or est_date(porteur):
                self.lien_date(porteur, role, date)
        for source, role, cible in liens_de_la_parenthese(mots):              # « ( 15 January 1861, Waldsassen – … ) » : les lieux, le nom de naissance
            if forme_utile(source) and forme_utile(cible) and source != cible:
                self.lien(source, role, cible)
        # les règles d'extraction par relation (REGLES_RELATIONS, ci-dessous) : chacune rend des événements et des liens à écrire
        doc_node = self.base.intern_in(LANGUE_DOCUMENTS, titre) if titre else None
        for regle in REGLES_RELATIONS:
            evenements_regle, liens_regle = regle(mots, titre)
            for verbe, parties, nie in evenements_regle:
                self.evenement(verbe, parties, nie, doc_node)
            for source, role, cible in liens_regle:
                if est_date(cible):
                    self.lien_date(source, role, cible)
                elif forme_utile(source) and forme_utile(cible) and source != cible:
                    self.lien(source, role, cible)
        # un événement par VERBE DE LA PHRASE (sa position), pas par lemme : deux phrases du même article qui emploient
        # « build » font deux événements
        evenements: dict[tuple[int, bool], tuple[str, list[tuple[str, str]]]] = {}
        for t in triplets(mots):
            if est_date(t.source):
                # une date dans un événement : la partie `temps`, en quantité (la préposition ne dit rien : « in 1995 » n'est pas un lieu)
                if 0 <= t.position < len(mots) and mots[t.position].categorie == "VERB" and forme_utile(t.cible):
                    evenements.setdefault((t.position, t.negation), (t.cible, []))[1].append((ROLE_TEMPS, t.source))
                continue
            if t.source == t.cible or not forme_utile(t.source) or not forme_utile(t.cible):
                self.compteurs["triplets_ecartes"] += 1
                continue
            if 0 <= t.position < len(mots) and mots[t.position].categorie == "VERB":
                evenements.setdefault((t.position, t.negation), (t.cible, []))[1].append((t.role, t.source))
            else:
                self.lien(t.source, t.role, t.cible)
        for (_, nie), (verbe, parties) in evenements.items():
            self.evenement(verbe, parties, nie, doc_node)

    def lien(self, source: str, role: str, cible: str) -> None:
        """Un lien de profil `source →rôle→ cible`, +1."""
        try:
            self.base.accumulate(self.notion(source), self.role(role), self.notion(cible), 1)
            self.compteurs["liens"] += 1
        except Exception:  # réflexif ou refus de takalaya : compté, pas fatal
            self.compteurs["erreurs_lien"] += 1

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
            self.compteurs["evenements_tronques"] += 1
            parts_ids = parts_ids[:PARTIES_MAX]
        if nie:
            parts_ids.append((self.polarite, self.non))
        try:
            e = self.base.event(self.notion(verbe), parts_ids)
        except Exception:
            self.compteurs["erreurs_evenement"] += 1
            return
        self.compteurs["evenements"] += 1
        if nie:
            self.compteurs["evenements_nies"] += 1
        self.evenements_distincts.add(e)
        if doc_node is not None:
            self.base.add_provenance(e, doc_node)

    def rapport(self) -> dict:
        return {**self.compteurs, "evenements_distincts": len(self.evenements_distincts),
                "notions_internees": len(self.notions), "roles": len(self.roles)}


def ingerer(base, documents: Iterable[list[Mot]], titres: list[str] | None, groupes_connus: set[str]) -> dict:
    """Passe 2 : tous les documents dans la base. Rend le rapport de l'ingestion."""
    ing = Ingestion(base, groupes_connus)
    for n, mots in enumerate(documents):
        ing.document(mots, titres[n] if titres and n < len(titres) else None)
        if n % 20_000 == 0 and n:
            print(f"      {n:,} documents, {ing.compteurs['evenements']:,} événements", file=sys.stderr)
    return ing.rapport()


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
    p.add_argument("--seuil-groupe", type=int, default=None, help="récurrence minimale d'un groupe nominal (défaut : selon la source)")
    p.add_argument("--sortie", type=Path, default=None, help="le fichier .rkyv (défaut : data/takalaya/<source>.rkyv)")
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
        else:
            n = exporter_corpus(spec["parquet"], corpus_texte, titres_fichier, args.limite)
        print(f"│  corpus     {n:,} articles exportés en {time.time() - t0:.0f} s → {corpus_texte}")
    # 2. analyser (spaCy, en parallèle, repris)
    t0 = time.time()
    processus = parallele.processus_pour_analyse(args.processus)
    deja = len(parallele.parts_analysees(dossier_parts))
    print(f"│  analyse    {processus} processus ; {deja} parts déjà là" if deja else f"│  analyse    {processus} processus")
    parallele.analyser_corpus(corpus_texte, dossier_parts, processus, barre=False)
    duree_analyse = time.time() - t0
    print(f"│  analyse    {len(parallele.parts_analysees(dossier_parts))} parts en {duree_analyse:.0f} s")
    # 3. ingérer
    t0 = time.time()
    groupes_connus = compter_groupes(documents_analyses(dossier_parts), seuil_groupe)
    print(f"│  groupes    {len(groupes_connus):,} groupes nominaux retenus (seuil {seuil_groupe}) en {time.time() - t0:.0f} s")
    titres = titres_fichier.read_text(encoding="utf-8").split("\n")
    t0 = time.time()
    base = takalaya.Takalaya(LANGUE_TEXTES, **FAMILLES)
    rapport = ingerer(base, documents_analyses(dossier_parts), titres, groupes_connus)
    duree_ingestion = time.time() - t0
    print(f"│  ingestion  {rapport['evenements']:,} événements ({rapport['evenements_distincts']:,} distincts), "
          f"{rapport['liens']:,} liens, {rapport['notions_internees']:,} notions, en {duree_ingestion:.0f} s")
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
    rapport.update({
        "source": nom, "articles": len([t for t in titres if t]), "seuil_groupe": seuil_groupe,
        "groupes_retenus": len(groupes_connus), "notion_count": base.notion_count(),
        "liens_profil": base.global_links_count(), "ids_alloues": base.allocated(),
        "duree_analyse_s": round(duree_analyse), "duree_ingestion_s": round(duree_ingestion),
        "duree_totale_s": round(time.time() - debut_total), "taille_octets": taille,
    })
    sortie.with_suffix(".rapport.json").write_text(json.dumps(rapport, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"╰─ total {time.time() - debut_total:.0f} s · rapport : {sortie.with_suffix('.rapport.json')}\n")
    print(exemple)


if __name__ == "__main__":
    main()
