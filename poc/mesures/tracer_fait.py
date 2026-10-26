#!/usr/bin/env python3
"""Tracer un fait de preuve dans la chaîne d'ingestion : à quelle étape il est perdu.

    .venv/bin/python poc/mesures/tracer_fait.py --sujet "Wearing Velvet Slippers Under A Golden Umbrella" --relation director --objet "Wunna"
    .venv/bin/python poc/mesures/tracer_fait.py --echantillon 20 --faits <verdicts du banc, JSONL>

À quoi ça sert : le banc (`banc_extracteur.py`) dit qu'un fait n'est pas dans la base (« non écrit ») ; il ne dit pas OÙ il s'est perdu.
Ce module rejoue l'ingestion réelle (`ingestion/vers_takalaya.operations_du_document`, dans son ordre) sur le paragraphe qui porte le fait,
garde les mots après chaque étape, et rend la première étape où le fait disparaît. Exemple réel : (Wearing Velvet Slippers Under A Golden
Umbrella, director, Wunna), phrase « … is a 1970 Burmese film directed by Maung Wunna » : l'arbre de spaCy relie bien le film et « Wunna »,
les deux noms deviennent chacun un mot, mais aucune opération émise ne les relie → verdict « règle ».

Les étapes rejouées, dans l'ordre d'`operations_du_document` : spaCy (les mots analysés, relus dans `poc/data/analyse/2wiki-contextes/`),
`detecter_dates`, `fusionner_noms_propres`, `fusionner_titre`, `ramener_pronoms`, `ramener_sujet_au_titre`, l'identité
(`identite.rattacher_document`), `fusionner_groupes_contigus`, `propager_sujet_relatives`, la coréférence (`entites.ramener_references`), puis
les règles de dates, la parenthèse biographique, chaque règle de `REGLES_RELATIONS`, l'extracteur (`cortex.extraction.triplets`), et
l'écriture (`Ingestion.appliquer` dans une base neuve qui ne contient que ce paragraphe). Le lecteur appris n'est pas rejoué
(`CORTEX_SANS_LECTEUR=1`, posé ici) : la base canonique du 26 octobre a été construite sans lui, et il demande la carte graphique.

Les verdicts (la première étape où le fait disparaît) :
- **spaCy** : l'arbre ne relie pas les deux — spaCy a coupé la phrase du jeu en deux phrases, le sujet dans l'une, l'objet dans l'autre ;
- **fusion** : l'objet (ou le sujet nommé) n'est jamais un seul mot à la fin des fusions — un nom coupé (« Maung » et « Wunna » séparés),
  absorbé dans un nom plus long, ou une date non reconnue ;
- **coréférence** : le sujet n'est pas nommé dans la phrase (« He was born… », « Born in Galați, his parents… ») et aucun mot de la phrase
  n'a été ramené à lui ;
- **règle** : les deux sont des mots de la même phrase de l'arbre (le détail donne le chemin et sa longueur en arcs), et aucune règle ni
  l'extracteur ne produit une opération qui les relie ;
- **rôle** : une opération relie les deux, mais avec un autre rôle ou une autre tête que ceux que le banc attend (`write{…}` pour director) ;
- **écriture** : l'opération attendue est produite puis écartée (`forme_utile`, plus de `PARTIES_MAX` parties) ou refusée par takalaya
  (les compteurs `erreurs_*` d'`Ingestion`) ;
- **résolution** : la base neuve a le fait sous les chaînes émises, mais le banc ne le retrouve pas sous les noms du jeu (graphie), ou la
  base canonique a l'opération et le banc ne l'atteint pas ;
- **rejeu ≠ base** : le code actuel émet et écrit le fait, la base canonique ne l'a pas — le code a changé depuis la construction de la base
  (ou l'index d'identité) : le fait est déjà rattrapé par la prochaine réingestion.

Ce qu'il écrit (commande) : le détail lisible étape par étape sur la sortie standard, et avec `--sortie` un JSONL, un fait par ligne.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import sys
from collections import Counter, deque
from pathlib import Path

os.environ.setdefault("CORTEX_SANS_LECTEUR", "1")   # la base canonique est sans lecteur appris ; et pas de carte graphique ici

RACINE_POC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE_POC))

from cortex import analyse  # noqa: E402
from cortex.comptage import declarer_noms_a_chiffres, forme_utile  # noqa: E402
from cortex.extraction import Mot, index_groupes, triplets  # noqa: E402
from ingestion import vers_takalaya as vt  # noqa: E402
from ingestion.dates import est_date, liens_de_la_parenthese, regles_dates  # noqa: E402
from ingestion.entites import (forme_du_titre, fusionner_groupes_contigus, fusionner_noms_propres, fusionner_titre,  # noqa: E402
                               propager_sujet_relatives, ramener_pronoms, ramener_sujet_au_titre)
from mesures.banc_extracteur import (RELATIONS_TAKALAYA, Banc, meme_nom_a_peu_pres, mots_de_contenu, numeros_differents,  # noqa: E402
                                     variantes_date, variantes_nom)

DONNEES = RACINE_POC / "data"
DOSSIER_PARTS = DONNEES / "analyse" / "2wiki-contextes"
FICHIER_TITRES = DONNEES / "corpus" / "2wiki-contextes.titres.txt"
FICHIER_CACHE = DONNEES / "mesures" / "tracer_fait.cache.json"   # les groupes retenus (seuil 3) et le nombre de documents par part
SEUIL_GROUPE = 3                                                 # celui de la source « 2wiki-contextes » (vers_takalaya.SOURCES)
DISTANCE_MAX = 6      # au-delà, un sujet grammatical plus proche de l'objet que le sujet désigne une coréférence manquée ; « X is a film directed by Y » : 5 arcs
PRONOMS_SUJET = frozenset({"he", "she", "it", "they", "his", "her", "its", "their", "him", "them", "who", "whose", "which"})
VERDICTS_TRACE = ("spaCy", "fusion", "coréférence", "règle", "rôle", "écriture", "résolution", "rejeu ≠ base")


# ── la correspondance entre un nom du jeu et un mot de l'analyse ──

def correspond(texte: str, nom: str, titre: str | None, date: bool) -> bool:
    """Un mot (sa base, en minuscules) est-il le nom du jeu ?

    Exemple : « maung wunna » pour « Wunna » → oui (`meme_nom_a_peu_pres`) ; « d:1970-00-00 » pour « 1970 » → oui ; « charles joel saunders »
    pour « Charles Saunders (director) » → oui ; le titre du paragraphe (« blind shaft ») pour le sujet « Blind Shaft » → oui.
    Ce qu'elle fait : une date se compare par l'année et le mois (0 = inconnu des deux côtés accepté) ; un nom par sa forme de titre, ses
    variantes (`variantes_nom`, sans le nom de famille seul) ou les mots de contenu ; le titre du paragraphe compte pour le nom quand le titre
    est ce nom (le sujet implicite ramené par les pronoms devient le titre).
    """
    if not texte:
        return False
    if date:
        if not est_date(texte):
            return False
        v = variantes_date(nom)
        if v is None:
            return False
        annee, mois = v
        parties = texte[2:].split("-")
        return parties[0] == annee and (mois == 0 or len(parties) < 2 or int(parties[1] or 0) in (0, mois))
    if est_date(texte):
        return False
    forme = forme_du_titre(nom)
    # sans le nom de famille seul (« cooper » pour « Tommy Cooper », « center » pour « Vermont Studio Center ») : un mot qui n'écrit qu'une
    # partie du nom est une coréférence non ramenée, pas le nom
    variantes = [v for v in variantes_nom(nom)[:4] if " " in v or v == forme]
    if texte == forme or texte in variantes:
        return True
    # un mot qui contient tout le nom (« maung wunna » pour « Wunna », « john stuart lord mount stuart » pour « John Stuart ») ; pas un mot qui
    # n'en a qu'une partie (« three- mile limit » pour « Outside the Three-Mile Limit » : le titre coupé)
    contenu, mots_texte = mots_de_contenu(nom), mots_de_contenu(texte)
    if contenu and contenu <= mots_texte and not numeros_differents(nom, texte) and (len(contenu) >= 2 or len(mots_texte) <= 2):
        return True
    return bool(titre) and texte == forme_du_titre(titre) and (forme_du_titre(titre) == forme or meme_nom_a_peu_pres(nom, titre))


def mots_du_nom_bruts(nom: str, date: bool) -> set[str]:
    """Les mots, en minuscules, qui signalent le nom dans l'arbre brut de spaCy (avant toute fusion).
    Exemple : « Maung Wunna » → {maung, wunna} ; « 20 March 1995 » → {1995, march}."""
    if date:
        v = variantes_date(nom)
        if v is None:
            return set()
        from ingestion.dates import MOIS
        return {v[0]} | {n for n, m in MOIS.items() if m == v[1]}
    entiers = set(nom.lower().split()) | {nom.lower().replace(".", "")}   # « U.S. » : le jeton de spaCy est « u.s. »
    return {m for m in mots_de_contenu(nom) if len(m) > 1} | {m for m in entiers if len(m) > 1}


# ── l'arbre ──

def phrases_de(mots: list[Mot]) -> list[int]:
    """La phrase de chaque mot : l'indice de sa racine (on remonte les gouverneurs jusqu'à −1). Exemple : deux phrases → [3,3,3,3,9,9,…]."""
    racine: list[int] = []
    for i in range(len(mots)):
        j, vus = i, 0
        while 0 <= mots[j].gouverneur < len(mots) and mots[j].gouverneur != j and vus < len(mots):
            j = mots[j].gouverneur
            vus += 1
        racine.append(j)
    return racine


def phrase_cible(mots: list[Mot], phrase: str) -> set[int]:
    """Les positions des mots de la phrase du jeu dans le document analysé : les phrases de l'arbre qu'elle contient.

    Exemple : « OSS 117 Mission for a Killer (French: Furia à Bahia pour OSS 117) is a 1965 French film » peut être coupée en deux phrases par
    spaCy ; les deux sont rendues (leurs mots sont presque tous dans la phrase du jeu), et la distance entre elles est alors « aucune ».
    Ce qu'elle fait : chaque phrase de l'arbre dont au moins la moitié des mots (et deux au moins) sont des mots de la phrase du jeu en fait
    partie ; à défaut, celle qui partage le plus de mots avec elle.
    """
    voulus = set(re.findall(r"\w+", phrase.lower()))
    par_phrase: dict[int, set[int]] = {}
    for i, r in enumerate(phrases_de(mots)):
        par_phrase.setdefault(r, set()).add(i)
    retenues: set[int] = set()
    meilleure, score = set(), -1.0
    for positions in par_phrase.values():
        mots_phrase = set()
        for i in positions:
            mots_phrase |= set(re.findall(r"\w+", (mots[i].forme or "").lower()))
        commun = len(mots_phrase & voulus)
        if commun >= 2 and commun >= 0.5 * len(mots_phrase):
            retenues |= positions
        s = commun / (len(voulus | mots_phrase) or 1)
        if s > score:
            meilleure, score = positions, s
    return retenues or meilleure


def distance(mots: list[Mot], depart: set[int], arrivee: set[int]) -> int | None:
    """Le nombre d'arcs de l'arbre (non orienté) entre le plus proche mot de `depart` et le plus proche de `arrivee` ; None s'ils ne sont pas
    reliés (deux phrases). Exemple : « He was born in Galați » : he → born → in → galați = 3."""
    if not depart or not arrivee:
        return None
    voisins: dict[int, list[int]] = {i: [] for i in range(len(mots))}
    for i, m in enumerate(mots):
        g = m.gouverneur
        if 0 <= g < len(mots) and g != i:
            voisins[i].append(g)
            voisins[g].append(i)
    vus = {i: 0 for i in depart}
    file = deque(depart)
    while file:
        i = file.popleft()
        if i in arrivee:
            return vus[i]
        for j in voisins[i]:
            if j not in vus:
                vus[j] = vus[i] + 1
                file.append(j)
    return None


def chemin_lisible(mots: list[Mot], depart: set[int], arrivee: set[int]) -> str:
    """Les bases des mots du plus court chemin entre les deux ensembles : « wunna ←pobj– by ←agent– direct ←acl– film »."""
    if not depart or not arrivee:
        return ""
    parent: dict[int, int] = {i: -1 for i in depart}
    file = deque(depart)
    fin = None
    while file:
        i = file.popleft()
        if i in arrivee:
            fin = i
            break
        voisins = [mots[i].gouverneur] if 0 <= mots[i].gouverneur < len(mots) else []
        voisins += [j for j, m in enumerate(mots) if m.gouverneur == i]
        for j in voisins:
            if j not in parent:
                parent[j] = i
                file.append(j)
    if fin is None:
        return ""
    noeuds = []
    while fin != -1:
        noeuds.append(fin)
        fin = parent[fin]
    return " – ".join(f"{mots[i].base}/{mots[i].relation}" for i in reversed(noeuds))


# ── le rejeu ──

PART_D_ANALYSE = re.compile(r"^part\d+\.gz$")


def parts_d_analyse(dossier: Path) -> list[Path]:
    """Les parts d'analyse spaCy du dossier, dans l'ordre — seulement `partNNNN.gz`.

    Pourquoi pas `cortex.parallele.parts_analysees` : elle prend `part*.gz`, et depuis le 26 octobre le lecteur appris
    (`ingestion/passe_lecteur.py`) écrit à côté `partNNNN.lecteur.jsonl.gz` ; le glob rend alors 1 024 fichiers au lieu de 512 et les titres
    ne sont plus alignés (constaté : « Matira Manisha » tombait sur un document vide)."""
    return sorted(p for p in dossier.glob("part*.gz") if PART_D_ANALYSE.match(p.name))


def compter_groupes_des_parts(parts: list[Path], processus: int) -> tuple[set[str], list[int]]:
    """La passe 1 de l'ingestion (`vers_takalaya._travail_groupes`) sur ces parts : les groupes retenus au seuil 3 et le nombre de documents
    de chaque part. Exemple : sur les 512 parts de 2wiki-contextes → 64 750 groupes (le rapport de la base canonique) et [107, 108, …]."""
    import multiprocessing as mp
    compteur: Counter = Counter()
    documents_par_part: list[int] = []
    with mp.Pool(processus) as pool:
        for n, partiel, _ in pool.imap(vt._travail_groupes, [str(p) for p in parts]):
            documents_par_part.append(n)
            compteur.update(partiel)
    return {f for f, n in compteur.items() if n >= SEUIL_GROUPE and forme_utile(f)}, documents_par_part

class Rejoueur:
    """Le rejeu de la chaîne d'ingestion sur un paragraphe de 2Wiki, étape par étape.

    Exemple : `r = Rejoueur()` ; `r.etapes(r.mots_du_paragraphe("Blind Shaft"), "Blind Shaft")` → [("spaCy", mots), ("dates", mots), …],
    les opérations émises, et le détail de chaque règle.
    Ce qu'il fait : charge (ou calcule une fois, puis met en cache dans `tracer_fait.cache.json`) les groupes nominaux retenus au seuil 3 et
    le nombre de documents par part — ce que l'ingestion calcule en passe 1 —, l'ordre des titres (une ligne par paragraphe, comme les
    parts), et relit le document voulu dans sa part.
    """

    def __init__(self, dossier_parts: Path = DOSSIER_PARTS, fichier_titres: Path = FICHIER_TITRES, processus: int = 4,
                 groupes: set[str] | None = None) -> None:
        vt.charger_regles()
        self.dossier_parts = dossier_parts
        if groupes is None:
            if FICHIER_CACHE.exists():
                cache = json.loads(FICHIER_CACHE.read_text(encoding="utf-8"))
                groupes, self.documents_par_part = set(cache["groupes"]), cache["documents_par_part"]
            else:
                groupes, self.documents_par_part = compter_groupes_des_parts(parts_d_analyse(dossier_parts), processus)
                FICHIER_CACHE.parent.mkdir(parents=True, exist_ok=True)
                FICHIER_CACHE.write_text(json.dumps({"groupes": sorted(groupes), "documents_par_part": self.documents_par_part}), encoding="utf-8")
        else:
            self.documents_par_part = []
        self.groupes_connus, index = index_groupes(groupes)
        self.lg_max = index["lg_max"]
        self.rang_titre: dict[str, int] = {}
        if fichier_titres.exists():
            for i, t in enumerate(fichier_titres.read_text(encoding="utf-8").split("\n")):
                self.rang_titre.setdefault(t, i)
            # comme `vers_takalaya.main` : les titres d'articles à chiffres sont des notions (« 45 fathers », `comptage.NOMS_A_CHIFFRES`),
            # sinon `forme_utile` les écarte dans le rejeu et non dans l'ingestion
            declarer_noms_a_chiffres(forme_du_titre(t) for t in self.rang_titre if t and any(c.isdigit() for c in t))
        self.parts = parts_d_analyse(dossier_parts) if dossier_parts.exists() else []
        self.cache_part: tuple[int, list[list[Mot]]] | None = None

    def mots_du_paragraphe(self, titre: str) -> list[Mot] | None:
        """Les mots analysés du paragraphe de ce titre (relus dans sa part), ou None si le titre n'est pas dans le corpus."""
        rang = self.rang_titre.get(titre)
        if rang is None or not self.documents_par_part:
            return None
        debut = 0
        for k, n in enumerate(self.documents_par_part):
            if rang < debut + n:
                if self.cache_part is None or self.cache_part[0] != k:
                    self.cache_part = (k, list(analyse.lire_analyse(self.parts[k])))
                return self.cache_part[1][rang - debut]
            debut += n
        return None

    def etapes(self, mots: list[Mot], titre: str | None) -> tuple[list[tuple[str, list[Mot]]], list[tuple], list[dict]]:
        """Rejoue `operations_du_document` en gardant les mots après chaque étape.

        Rend (les étapes [(nom, mots)], les opérations émises dans l'ordre d'`operations_du_document`, les candidats bruts
        [{"source": règle, "genre", "tete"/"role", "parties"/…, "garde": émis ou écarté}]). Le rejeu est vérifié contre
        `operations_du_document` lui-même (`rejeu_fidele`) : si le module change, l'écart se voit.
        """
        from ingestion.entites import ramener_references
        from ingestion.identite import rattacher_document
        etapes: list[tuple[str, list[Mot]]] = [("spaCy", mots)]
        operations: list[tuple] = []
        candidats: list[dict] = []
        mots = vt.detecter_dates(mots); etapes.append(("dates", mots))  # noqa: E702
        mots = fusionner_noms_propres(mots); etapes.append(("noms propres", mots))  # noqa: E702
        mots = fusionner_titre(mots, titre); etapes.append(("titre", mots))  # noqa: E702
        mots = ramener_pronoms(mots, titre); etapes.append(("pronoms", mots))  # noqa: E702
        mots, alias = ramener_sujet_au_titre(mots, titre); etapes.append(("sujet au titre", mots))  # noqa: E702
        mots = rattacher_document(mots, titre, operations); etapes.append(("identité", mots))  # noqa: E702
        if self.groupes_connus:
            mots = fusionner_groupes_contigus(mots, self.groupes_connus, self.lg_max)
        etapes.append(("groupes", mots))
        mots = propager_sujet_relatives(mots); etapes.append(("relatives", mots))  # noqa: E702
        mots = ramener_references(mots, titre, faits_avant=lambda fin, m=mots: [e for regle in vt.REGLES_RELATIONS for e in regle(m[:fin], titre)[0]])
        etapes.append(("coréférence", mots))
        if alias and titre and forme_utile(alias):
            operations.append(("lien", forme_du_titre(titre), vt.ROLE_ALIAS, alias))
        for date, role, porteur in regles_dates(mots):
            garde = forme_utile(porteur) or est_date(porteur)
            candidats.append({"source": "dates", "genre": "lien", "parties": [("source", porteur), (role, date)], "garde": garde})
            if garde:
                operations.append(("lien_date", porteur, role, date))
        for source, role, cible in liens_de_la_parenthese(mots):
            garde = forme_utile(source) and forme_utile(cible) and source != cible
            candidats.append({"source": "parenthèse", "genre": "lien", "parties": [("source", source), (role, cible)], "garde": garde})
            if garde:
                operations.append(("lien", source, role, cible))
        operations.append(("document",))
        for regle in vt.REGLES_RELATIONS:
            nom_regle = f"{regle.__module__.split('.')[-1]}.{regle.__name__}"
            evenements_regle, liens_regle = regle(mots, titre)
            for verbe, parties, nie in evenements_regle:
                candidats.append({"source": nom_regle, "genre": "evenement", "tete": verbe, "parties": list(parties), "garde": True})
                operations.append(("evenement", verbe, list(parties), bool(nie)))
            for source, role, cible in liens_regle:
                if est_date(cible):
                    garde = True
                    operations.append(("lien_date", source, role, cible))
                else:
                    garde = forme_utile(source) and forme_utile(cible) and source != cible
                    if garde:
                        operations.append(("lien", source, role, cible))
                candidats.append({"source": nom_regle, "genre": "lien", "parties": [("source", source), (role, cible)], "garde": garde})
        evenements: dict[tuple[int, bool], tuple[str, list[tuple[str, str]]]] = {}
        evenements_bruts: dict[tuple[int, bool], tuple[str, list[tuple[str, str]]]] = {}   # avec les parties écartées par `forme_utile`
        ecartes = 0
        for t in triplets(mots):
            if 0 <= t.position < len(mots) and mots[t.position].categorie == "VERB" and t.source != t.cible:
                evenements_bruts.setdefault((t.position, t.negation), (t.cible, []))[1].append((vt.ROLE_TEMPS if est_date(t.source) else t.role, t.source))
            verbe = 0 <= t.position < len(mots) and mots[t.position].categorie == "VERB"
            if est_date(t.source):
                if verbe and forme_utile(t.cible):
                    evenements.setdefault((t.position, t.negation), (t.cible, []))[1].append((vt.ROLE_TEMPS, t.source))
                else:
                    candidats.append({"source": "extracteur", "genre": "lien", "parties": [("source", t.source), (t.role, t.cible)], "garde": False})
                continue
            if t.source == t.cible or not forme_utile(t.source) or not forme_utile(t.cible):
                ecartes += 1
                candidats.append({"source": "extracteur", "genre": "evenement" if verbe else "lien", "tete": t.cible,
                                  "parties": [(t.role, t.source), ("tête", t.cible)], "garde": False})
                continue
            if verbe:
                evenements.setdefault((t.position, t.negation), (t.cible, []))[1].append((t.role, t.source))
            else:
                operations.append(("lien", t.source, t.role, t.cible))
                candidats.append({"source": "extracteur", "genre": "lien", "parties": [("source", t.source), (t.role, t.cible)], "garde": True})
        if ecartes:
            operations.append(("ecartes", ecartes))
        for (_, nie), (verbe, parties) in evenements.items():
            operations.append(("evenement", verbe, parties, nie))
            candidats.append({"source": "extracteur", "genre": "evenement", "tete": verbe, "parties": list(parties),
                              "garde": len({p for p in parties}) <= vt.PARTIES_MAX})
        for cle, (verbe, parties) in evenements_bruts.items():
            if parties != evenements.get(cle, (verbe, []))[1]:
                # « Holocaust 2000 is a film directed by Alberto De Martino » : la partie `patient: holocaust 2000` est écartée (un chiffre)
                candidats.append({"source": "extracteur", "genre": "evenement", "tete": verbe, "parties": list(parties), "garde": False})
        return etapes, operations, candidats

    def rejeu_fidele(self, mots: list[Mot], titre: str | None, operations: list[tuple]) -> bool:
        """Le rejeu émet-il exactement ce qu'émet `operations_du_document` ? (faux si `vers_takalaya.py` a changé depuis ce module)"""
        return vt.operations_du_document(mots, titre, self.groupes_connus, self.lg_max) == operations


# ── le verdict ──

RELATIONS_SUJET = frozenset({"nsubj", "nsubjpass", "csubj"})


def formes_du_nom(mots: list[Mot], positions: set[int], nom: str, titre: str | None, date: bool) -> tuple[set[int], set[int], set[str]]:
    """Où est le nom parmi ces positions : (positions où un mot EST le nom, positions où un mot l'absorbe proprement, mots qui l'absorbent mal).

    Exemple : « Yale » dans [« yale university », « professor »] → ({}, {0}, {}) : « yale university » contient tous les mots de « Yale » et un
    seul de plus, c'est le même lieu écrit plus long ; « US » dans « assumption parish louisiana us » → ({}, {}, {« assumption parish
    louisiana us »}) : trois mots de plus, la fusion a collé d'autres noms au sien.
    Ce qu'elle fait : `correspond` d'abord ; sinon un mot dont les mots de contenu contiennent tous ceux du nom, avec au plus deux de plus, est
    une absorption propre ; un mot qui en contient une partie seulement, ou trois de plus, est une absorption fautive.
    """
    exacts, propres, fautifs = set(), set(), set()
    contenu = mots_de_contenu(nom) if not date else set()
    for i in positions:
        b = mots[i].base or ""
        mots_b = set(re.findall(r"\w+", b.lower().replace("-", " ")))
        if correspond(b, nom, titre, date):
            # « naftuli nathan hertz juran gura humorului » contient « Gura Humorului » mais quatre mots de plus : une fusion fautive
            if date or b == forme_du_titre(titre or "") or len(mots_b - contenu) <= 2:
                exacts.add(i)
            else:
                fautifs.add(b)
            continue
        if date or not contenu or est_date(b):
            continue
        if contenu <= mots_b and len(mots_b - contenu) <= 2 and mots[i].categorie == "PROPN":
            propres.add(i)   # « yale university » pour « Yale » ; pas « german horror film » pour « German » (un groupe nominal commun)
        elif contenu & mots_b and any(len(m) > 3 for m in contenu & mots_b):
            fautifs.add(b)
    return exacts, propres, fautifs


def _relie(candidat: dict, accepte_s, accepte_o) -> tuple[bool, bool, str, str]:
    """Le candidat relie-t-il le sujet et l'objet ? `accepte_s(texte)` / `accepte_o(texte)` disent si une chaîne est le sujet / l'objet.
    Rend (sujet présent, objet présent, rôle du sujet, rôle de l'objet) ; pour un lien `source →rôle→ cible`, le rôle de la source est
    « source »."""
    if candidat["genre"] == "lien":
        (_, source), (role, cible) = candidat["parties"]
        if accepte_s(source) and accepte_o(cible):
            return True, True, "source", role
        if accepte_s(cible) and accepte_o(source):
            return True, True, role, "source"
        return accepte_s(source) or accepte_s(cible), accepte_o(source) or accepte_o(cible), "", ""
    rs = ro = ""
    for role, texte in candidat["parties"]:
        if not rs and accepte_s(texte):
            rs = role
        elif not ro and accepte_o(texte):
            ro = role
    return bool(rs), bool(ro), rs, ro


def attendu(candidat: dict, relation: str, role_s: str, role_o: str) -> bool:
    """Le candidat porte-t-il la relation avec les rôles que le banc attend (`RELATIONS_TAKALAYA`) ?
    Exemple : director : `direct{patient: film, agent: Y}` → oui ; `write{patient: film, agent: Y}` → non."""
    table = RELATIONS_TAKALAYA.get(relation)
    if table is None:
        return True       # relation sans table : le banc accepte tout lien direct
    if candidat["genre"] == "lien":
        return role_s == "source" and role_o in table["liens"]
    return any(candidat.get("tete") == tete and role_s in roles_s and role_o in roles_o for tete, roles_s, roles_o in table["evenements"])


def operation_dans_base(base, candidat: dict, role_s: str, role_o: str) -> bool:
    """La base canonique a-t-elle exactement cette opération, sous les chaînes émises ?
    Exemple : `direct{patient: blind shaft, agent: li yang}` → vrai si un événement de tête `direct` a ces deux parties."""
    from ingestion.dates import valeur_de_date

    def meme(p: int, texte: str) -> bool:
        return base.name(p) == texte or (est_date(texte) and str(valeur_de_date(texte)) in (base.render(p) or ""))
    try:
        if candidat["genre"] == "lien":
            (_, source), (role, cible) = candidat["parties"]
            s = base.id(source)
            return s is not None and any(n > 0 and base.name(r) == role and meme(c, cible) for r, c, n in base.links_typed(s))
        parties = dict(candidat["parties"])
        tete, porteur = base.id(candidat["tete"]), base.id(parties.get(role_s, ""))
        if tete is None or porteur is None:
            return False
        for ev in base.occurrences_all(porteur)[:5000]:
            if base.head(ev) == tete and (base.compound_count(ev) or 0) > 0 and \
                    any(base.name(r) == role_o and meme(p, parties.get(role_o, "")) for r, p in base.parts(ev)):
                return True
    except Exception:
        return False
    return False


def graphie_fautive(texte: str, nom: str) -> bool:
    """La chaîne émise pour un nom est-elle un nom mal coupé ? Une ponctuation finale (« mrinal sen. »), ou un mot collé devant ou derrière le
    nom entier (« matira manisha man » pour « Matira Manisha »)."""
    forme = forme_du_titre(nom)
    return texte != forme and (texte.rstrip(".,;:!?'\"") != texte or texte.startswith(forme + " ") or texte.endswith(" " + forme))


def tracer(rejoueur: Rejoueur, question: dict, sujet: str, relation: str, objet: str, titre: str, phrase: str, lecture: str = "",
           base_canonique=None) -> dict:
    """Le verdict d'un fait dans la chaîne : la première étape où il disparaît, avec ce qui le montre.

    Exemple : (Wearing Velvet Slippers under a Golden Umbrella, director, Wunna), phrase « … is a 1970 Burmese film directed by Maung Wunna » →
    « règle » : le film et « maung wunna » sont deux mots de la phrase, à 6 arcs (… be/ROOT – film/attr – direct/acl – by/agent – maung
    wunna), et aucune opération ne les relie (spaCy a lu le titre comme sujet de « see », la règle des relatives ne s'applique pas).
    Ce qu'elle fait : relit le paragraphe, rejoue les étapes (`Rejoueur.etapes`) ; dans l'arbre brut, mesure la distance entre l'objet et le
    plus proche des mots du sujet, des pronoms ou du sujet grammatical de la phrase (spaCy si aucun chemin) ; suit l'objet et le
    sujet d'étape en étape (`formes_du_nom` : le mot exact ou une absorption propre ; l'étape où il disparaît donne fusion ou coréférence) ;
    cherche parmi les candidats (règles, extracteur) celui qui relie les deux (écriture s'il est écarté, rôle s'il a un autre rôle) ; si
    l'opération attendue est émise, écrit le paragraphe dans une base neuve et y rejoue le banc (résolution, rejeu ≠ base, écriture).
    """
    import takalaya
    date = bool(RELATIONS_TAKALAYA.get(relation, {}).get("date")) or variantes_date(objet) is not None and bool(re.search(r"\d", objet))
    titre_o = None if date else titre
    sortie: dict = {"sujet": sujet, "relation": relation, "objet": objet, "titre": titre, "phrase": phrase, "lecture": lecture,
                    "verdict": "", "etape": "", "detail": "", "etapes": [], "candidats": [], "rejeu_fidele": None}

    def decide(verdict: str, detail: str, etape: str = "") -> dict:
        sortie.update(verdict=verdict, detail=detail, etape=etape)
        return sortie

    mots0 = rejoueur.mots_du_paragraphe(titre)
    if mots0 is None:
        return decide("", "paragraphe absent du corpus analysé")
    etapes, operations, candidats = rejoueur.etapes(mots0, titre)
    sortie["rejeu_fidele"] = rejoueur.rejeu_fidele(mots0, titre, operations)
    article_du_sujet = lecture.startswith("article du sujet")
    # 1. l'arbre brut : l'objet est-il à portée du sujet (ses mots, un pronom, ou le sujet grammatical de la phrase de l'article) ?
    mots = etapes[0][1]
    cible = phrase_cible(mots, phrase)
    bruts_s, bruts_o = mots_du_nom_bruts(sujet, False), mots_du_nom_bruts(objet, date)
    def mots_de(i: int) -> set[str]:
        f = (mots[i].forme or "").lower()
        return {f} | set(re.findall(r"\w+", f))   # « french/ » : le jeton garde la barre
    pos_s = {i for i in cible if mots_de(i) & bruts_s}
    pos_pronoms = {i for i in cible if (mots[i].forme or "").lower() in PRONOMS_SUJET}
    pos_racine = {i for i in cible if mots[i].relation in RELATIONS_SUJET} if article_du_sujet else set()
    pos_o = {i for i in cible if mots_de(i) & bruts_o}
    distances = {k: distance(mots, p, pos_o) for k, p in (("nom", pos_s), ("pronom", pos_pronoms), ("sujet de la phrase", pos_racine)) if p}
    connues = {k: d for k, d in distances.items() if d is not None}
    d0 = min(connues.values()) if connues else None
    sortie["etapes"].append({"etape": "spaCy", "distances": distances, "chemin": chemin_lisible(mots, pos_s or pos_pronoms or pos_racine, pos_o)})
    # 2. l'objet et le sujet d'étape en étape
    presence_o, presence_s = [], []
    for nom_etape, mots in etapes[1:]:
        cible = phrase_cible(mots, phrase)
        eo, po, fo = formes_du_nom(mots, cible, objet, titre_o, date)
        es, ps, fs = formes_du_nom(mots, cible, sujet, titre, False)
        presence_o.append(bool(eo | po))
        presence_s.append(bool(es | ps))
        d = distance(mots, es | ps, eo | po)
        sortie["etapes"].append({"etape": nom_etape, "sujet": sorted({mots[i].base for i in es | ps}), "objet": sorted({mots[i].base for i in eo | po}),
                                 "objet_mal_absorbe": sorted(fo)[:3], "sujet_mal_absorbe": sorted(fs)[:3], "distance": d,
                                 "chemin": chemin_lisible(mots, es | ps, eo | po) if d is not None else ""})
    final = sortie["etapes"][-1]
    mots_f = etapes[-1][1]
    cible_f = phrase_cible(mots_f, phrase)
    eo, po, fo = formes_du_nom(mots_f, cible_f, objet, titre_o, date)
    es, ps, fs = formes_du_nom(mots_f, cible_f, sujet, titre, False)
    formes_o = {mots_f[i].base for i in eo | po}
    formes_s = {mots_f[i].base for i in es | ps}
    # 3. les candidats qui relient les deux
    relies = []
    for c in candidats:
        s_ok, o_ok, rs, ro = _relie(c, lambda t: t in formes_s or correspond(t, sujet, titre, False),
                                    lambda t: t in formes_o or correspond(t, objet, titre_o, date))
        if s_ok and o_ok and (rs or ro) and rs != ro:
            relies.append((c, rs, ro, attendu(c, relation, rs, ro)))
    sortie["candidats"] = [{"source": c["source"], "genre": c["genre"], "tete": c.get("tete", ""), "parties": c["parties"][:6],
                            "garde": c["garde"], "attendu": a} for c, _, _, a in relies[:6]]
    bons = [(c, rs, ro) for c, rs, ro, a in relies if a]
    bons_gardes = [(c, rs, ro) for c, rs, ro in bons if c["garde"]]
    autres = [(c, rs, ro) for c, rs, ro, a in relies if not a]
    if bons_gardes:
        # 4. émis : la base neuve (ce seul paragraphe) et le banc sur elle
        c, rs, ro = bons_gardes[0]
        parties = dict(c["parties"])
        texte_op = f"{c.get('tete', '')}{parties}"
        emis_s, emis_o = parties.get(rs, ""), parties.get(ro, "")
        if graphie_fautive(emis_s, sujet) or (not date and graphie_fautive(emis_o, objet)):
            return decide("fusion", f"émis sous un nom mal coupé : {texte_op} ({c['source']})", "écrit")
        t = takalaya.Takalaya("en", **vt.FAMILLES)
        ing = vt.Ingestion(t)
        ing.appliquer(operations, titre)
        erreurs = {k: v for k, v in ing.compteurs.items() if k.startswith("erreurs") or k == "evenements_tronques"}
        v_neuve = Banc(t).verdict(question, sujet, relation, objet)
        if v_neuve["verdict"] == "écrit juste":
            if base_canonique is not None and operation_dans_base(base_canonique, c, rs, ro):
                return decide("résolution", f"la base canonique a {texte_op}, le banc ne l'atteint pas sous « {sujet} » / « {objet} »", "banc")
            return decide("rejeu ≠ base", f"le code actuel émet et écrit {texte_op} ({c['source']}) ; la base canonique ne l'a pas", "base")
        if erreurs:
            return decide("écriture", f"{texte_op} émis, refus à l'écriture : {erreurs}", "écriture")
        return decide("résolution", f"{texte_op} émis et écrit, le banc ne le retrouve pas dans la base neuve ({v_neuve['verdict']})", "banc")
    # 5. avant l'émission
    if d0 is None and not (pos_s or pos_pronoms or pos_racine):
        pass   # sujet ni nommé, ni pronom, ni sujet grammatical : la coréférence le dira plus bas
    elif d0 is None:
        return decide("spaCy", f"arbre brut : le sujet et l'objet ne sont pas dans la même phrase de l'arbre ({distances})", "spaCy")
    racine_f = {i for i in cible_f if mots_f[i].relation in RELATIONS_SUJET and i not in es | ps | eo | po and mots_f[i].categorie == "PROPN"
                and (mots_f[i].base or "") not in PRONOMS_SUJET} if article_du_sujet else set()
    d_r = distance(mots_f, racine_f, eo | po)
    racine_toute = {i for i in cible_f if mots_f[i].relation in RELATIONS_SUJET and i not in es | ps | eo | po
                    and (mots_f[i].base or "") not in PRONOMS_SUJET} if article_du_sujet else set()
    if formes_o and formes_s and d_r is not None and (final["distance"] is None or d_r < final["distance"]) and not bons:
        nom_r = sorted({mots_f[i].base for i in racine_f})[:2]
        return decide("coréférence", f"le sujet de la phrase {nom_r} (nom propre, {d_r} arcs de l'objet) n'est pas ramené à « {sujet} »",
                      "sujet au titre")
    if es & eo and not (es - eo) and sujet != objet:
        return decide("fusion", f"le même mot porte le sujet et l'objet : {sorted(formes_s)}", "identité/fusion")
    noms_etapes = [n for n, _ in etapes[1:]]
    if not formes_o:
        perdu = next((noms_etapes[k + 1] for k in range(len(presence_o) - 1) if presence_o[k] and not any(presence_o[k + 1:])), "")
        detail = (f"l'objet disparaît à l'étape « {perdu} »" if perdu else "l'objet n'est jamais un seul mot") + \
            (f" ; absorbé dans {sorted(fo)[:2]}" if fo else "")
        return decide("coréférence" if perdu == "coréférence" else "fusion", detail, perdu or "noms propres")
    if not formes_s:
        perdu = next((noms_etapes[k + 1] for k in range(len(presence_s) - 1) if presence_s[k] and not any(presence_s[k + 1:])), "")
        if perdu and perdu != "coréférence":
            return decide("fusion", f"le sujet disparaît à l'étape « {perdu} »" + (f" ; absorbé dans {sorted(fs)[:2]}" if fs else ""), perdu)
        mots_bruts = set()
        for i in phrase_cible(etapes[0][1], phrase):
            mots_bruts |= set(re.findall(r"\w+", (etapes[0][1][i].forme or "").lower()))
        nom_complet = bool(mots_de_contenu(sujet)) and mots_de_contenu(sujet) <= mots_bruts
        if not nom_complet or perdu == "coréférence":
            partiel = sorted(fs)[:2] if fs else ""
            return decide("coréférence", f"sujet implicite ou nommé en partie{' (' + str(partiel) + ')' if partiel else ''}, aucun mot de la phrase"
                          f" ramené à « {sujet} »", "coréférence")
        return decide("fusion", "le sujet écrit en entier n'est jamais un seul mot" + (f" ; absorbé dans {sorted(fs)[:2]}" if fs else ""), "noms propres")
    if bons:
        c, _, _ = bons[0]
        return decide("écriture", f"produit puis écarté (forme_utile, {vt.PARTIES_MAX} parties au plus) : {c['source']} {c.get('tete', '')}{c['parties'][:4]}",
                      "écriture")
    if autres:
        c, rs, ro = autres[0]
        return decide("rôle", f"{c['source']} : {c.get('tete', '') or c['genre']}{{{rs}: sujet, {ro}: objet}}", c["source"])
    d_f = final["distance"]
    if d_f is None:
        d_r = distance(mots_f, racine_toute, eo | po)
        if d_r is not None and d_r <= DISTANCE_MAX:
            nom_r = sorted({mots_f[i].base for i in racine_toute})[:2]
            return decide("coréférence", f"le sujet de la phrase {nom_r} n'est pas ramené à « {sujet} » ({d_r} arcs de l'objet)", "sujet au titre")
        return decide("spaCy", "après les fusions, le sujet et l'objet ne sont pas dans la même phrase de l'arbre", "spaCy")
    return decide("règle", f"{d_f} arcs, aucune opération ne les relie : {final['chemin'][:200]}", "règles")


# ── la commande ──

def lisible(t: dict) -> str:
    """Le détail d'un tracé, une étape par ligne."""
    lignes = [f"({t['sujet']}, {t['relation']}, {t['objet']})  →  {t['verdict']} [{t['etape']}] : {t['detail']}", f"   [{t['titre']}] {t['phrase'][:300]}"]
    for s in t["etapes"]:
        if s["etape"] == "spaCy":
            lignes.append(f"   {'spaCy':<15} distances={s['distances']} {s['chemin'][:160]}")
        else:
            lignes.append(f"   {s['etape']:<15} sujet={s['sujet']} objet={s['objet']} distance={s['distance']} {s.get('chemin', '')[:160]}"
                          + (f" mal absorbé={s['objet_mal_absorbe']}" if s['objet_mal_absorbe'] else ""))
    for c in t["candidats"]:
        lignes.append(f"   candidat {c['source']} {c['tete']} {c['parties']} garde={c['garde']} attendu={c['attendu']}")
    if t.get("rejeu_fidele") is False:
        lignes.append("   (rejeu ≠ operations_du_document : vers_takalaya.py a changé, le tracé est indicatif)")
    return "\n".join(lignes)


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--jeu", type=Path, default=DONNEES / "jeux" / "2wiki" / "dev.json")
    p.add_argument("--base", type=Path, default=DONNEES / "takalaya" / "2wiki-contextes.rkyv")
    p.add_argument("--sujet")
    p.add_argument("--relation")
    p.add_argument("--objet")
    p.add_argument("--faits", type=Path, help="les verdicts du banc (banc_extracteur.py --faits) pour --echantillon")
    p.add_argument("--echantillon", type=int, default=0, help="N faits « non écrit » tirés au sort dans --faits")
    p.add_argument("--graine", type=int, default=0)
    p.add_argument("--sortie", type=Path, default=None)
    args = p.parse_args(argv)
    import takalaya
    from mesures.banc_extracteur import phrase_porteuse
    questions = json.loads(args.jeu.read_text(encoding="utf-8"))
    base = takalaya.Takalaya.load(str(args.base))
    rejoueur = Rejoueur()
    a_tracer: list[tuple[dict, str, str, str, str, str, str]] = []
    if args.sujet:
        for q in questions:
            for s, r, o in q.get("evidences", []):
                if s == args.sujet and o == args.objet and (args.relation is None or r == args.relation):
                    titre, phrase, lecture = phrase_porteuse(q, s, o)
                    a_tracer.append((q, s, r, o, titre, phrase, lecture))
                    break
            if a_tracer:
                break
    elif args.echantillon:
        faits = [json.loads(l) for l in open(args.faits, encoding="utf-8")]
        non_ecrits = [f for f in faits if f["verdict"] == "non écrit"]
        for f in random.Random(args.graine).sample(non_ecrits, min(args.echantillon, len(non_ecrits))):
            a_tracer.append((questions[f["q"]], f["sujet"], f["relation"], f["objet"], f["titre"], f["phrase"], f["lecture"]))
    resultats = [tracer(rejoueur, *x, base_canonique=base) for x in a_tracer]
    for t in resultats:
        print(lisible(t), "\n")
    print(Counter(t["verdict"] for t in resultats).most_common())
    if args.sortie:
        with open(args.sortie, "w", encoding="utf-8") as f:
            for t in resultats:
                f.write(json.dumps(t, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
