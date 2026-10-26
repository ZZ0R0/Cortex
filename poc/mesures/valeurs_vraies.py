#!/usr/bin/env python3
"""Les noms et les valeurs vraies d'une entité selon Wikidata, pour les bancs (PLAN-INTELLECT §8.13).

À quoi ça sert : deux défauts de mesure des bancs (`banc_extracteur.py`, `banc_musique.py`, `banc_wikidata.py`), relevés le 26 octobre 2026
sur le banc du jeu V2 (`wikidata-test`, occupation : 1 744 « écrit faux », 1 131 « absent du paragraphe » sur 5 912 faits) :

- **le nom de l'objet** : le banc cherchait l'objet sous son seul libellé Wikidata (« association football player ») alors que le texte
  l'écrit autrement (« footballer ») ; le fait comptait « absent du paragraphe » à tort. Ce module donne les autres noms d'un élément :
  son titre d'article, ses alias, son gentilé (« American » pour les États-Unis) ;
- **l'autre valeur vraie** : une personne a plusieurs métiers, écoles, nationalités, conjoints. William Trager (Q2580792) a étudié à
  Rutgers ET à Harvard ; la base a `study{agent: william trager, lieu: rutgers university}`, le fait demandé est Harvard → le banc disait
  « écrit faux », alors que la valeur écrite est vraie. Ce module donne, pour un sujet et une relation, toutes les valeurs que Wikidata
  déclare (`fait` de `wikidata_enwiki.sqlite`, rang « truthy »), avec leurs noms.

Les noms d'un élément sont rangés en deux familles, parce qu'ils ne méritent pas la même tolérance :
- **tolérants** : le libellé anglais (sorte L) et le titre d'article sans sa parenthèse (sorte T) — le nom que l'élément porte ;
- **exacts** : les alias (sorte A, toutes langues) et le gentilé (sorte D). Un alias est souvent un mot générique (« player » est un alias
  de « association football player », Q937857) ; il ne compte que si la valeur de la base l'écrit exactement, et jamais quand il est le titre
  d'un autre article (« Russia », alias de l'Empire russe, est le titre de la Russie).

Exemple : `ValeursVraies().valeurs(2580792, "educated at")` → [{qid: 499451, tolerants: ["Rutgers University"], exacts: […]},
{qid: 13371, tolerants: ["Harvard University"], exacts: ["Harvard", …]}, …].
"""

from __future__ import annotations

import re
import sqlite3
import sys
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE_POC))

from ingestion.entites import forme_du_titre  # noqa: E402

BASE_WIKIDATA = RACINE_POC / "data" / "jeux" / "wikidata" / "wikidata_enwiki.sqlite"
# Les relations de 2Wiki dont le nom n'est plus le libellé Wikidata de la propriété (vérifié le 26 octobre 2026 : P112 s'appelle « founder »)
PROPRIETE_DE_LA_RELATION = {"founded by": 112}
PARENTHESE_FINALE = re.compile(r"\s*\([^)]*\)\s*$")


def ecriture_gardee(forme: str) -> bool:
    """Un alias que le banc peut comparer : trois caractères au moins (ou un sigle de deux majuscules, « UK »), pas un nombre seul, pas un
    mot vide (« He », « One » — les règles de `jeux.wikidata_aligner.ecritures_utiles`).
    Exemple : « footballer » → vrai ; « He » → faux ; « 12 » → faux ; « UK » → vrai."""
    from jeux.wikidata_aligner import ecritures_utiles
    return bool(ecritures_utiles([(forme, "A")]))


class ValeursVraies:
    """L'accès en lecture à `wikidata_enwiki.sqlite` : les noms d'un élément, les valeurs vraies d'un sujet pour une relation, le qid d'un titre.

    Exemple : `.noms(33999)` → {"tolerants": ["actor", "Actor"], "exacts": ["actress", "actors", …]} ; `.pid("educated at")` → 69 ;
    `.qid_du_titre("Blind Shaft")` → 851284.
    Ce qu'elle fait : une connexion en lecture seule (`immutable`), des caches par qid ; le libellé d'une propriété → son numéro, par la table
    `propriete` (et `PROPRIETE_DE_LA_RELATION` pour les noms de 2Wiki qui ont changé).
    """

    def __init__(self, chemin: Path = BASE_WIKIDATA) -> None:
        self.db = sqlite3.connect(f"file:{chemin}?mode=ro&immutable=1", uri=True)
        self.cache_noms: dict[int, dict[str, list[str]]] = {}
        self.cache_pids: dict[str, int | None] = dict(PROPRIETE_DE_LA_RELATION)

    def pid(self, relation: str) -> int | None:
        """Le numéro de la propriété Wikidata d'une relation (nom de 2Wiki ou libellé Wikidata). Exemple : « occupation » → 106."""
        if relation not in self.cache_pids:
            ligne = self.db.execute("SELECT pid FROM propriete WHERE libelle = ? AND type = 'WikibaseItem'", (relation,)).fetchone()
            self.cache_pids[relation] = ligne[0] if ligne else None
        return self.cache_pids[relation]

    def existe(self, q: int) -> bool:
        """L'élément a-t-il un article de Wikipédia anglais (une ligne de `entite`) ? Exemple : 2580792 → vrai."""
        return self.db.execute("SELECT 1 FROM entite WHERE q = ?", (q,)).fetchone() is not None

    def qid_du_titre(self, titre: str) -> int | None:
        """Le qid de l'article de ce titre (sorte T de `nom`), ou None ; plusieurs éléments au même titre → None (le banc ne devine pas).
        Exemple : « Blind Shaft » → 851284."""
        qs = {q for (q,) in self.db.execute("SELECT q FROM nom WHERE forme = ? AND sorte = 'T'", (titre,))}
        return next(iter(qs)) if len(qs) == 1 else None

    def noms(self, q: int) -> dict[str, list[str]]:
        """Les noms d'un élément : {"tolerants": libellés et titres (sans parenthèse), "exacts": alias et gentilés gardés (`ecriture_gardee`)}.
        Exemple : 937857 → {"tolerants": ["association football player"], "exacts": ["football player", "footballer", "player", …]}."""
        if q not in self.cache_noms:
            if len(self.cache_noms) > 200_000:
                self.cache_noms.clear()
            tolerants: list[str] = []
            exacts: list[str] = []
            for forme, sorte in self.db.execute("SELECT forme, sorte FROM nom WHERE q = ?", (q,)):
                if sorte in ("L", "T"):
                    f = PARENTHESE_FINALE.sub("", forme).strip() or forme
                    if f not in tolerants:
                        tolerants.append(f)
                elif sorte in ("A", "D") and forme not in exacts and ecriture_gardee(forme):
                    exacts.append(forme)
            # un alias qui est le titre d'un AUTRE article nomme d'abord cet autre élément : « Russia » est un alias de l'Empire russe (Q34266)
            # et le titre de la Russie (Q159) — la notion « russia » de la base n'est pas l'Empire (audit du 26 octobre 2026, Lewis Milestone)
            # (une page d'homonymie ne compte pas : « American » est le titre d'une telle page, et reste le gentilé des États-Unis)
            exacts = [e for e in exacts if e not in tolerants and self.db.execute(
                "SELECT 1 FROM nom n JOIN entite x ON x.q = n.q WHERE n.forme = ? AND n.sorte = 'T' AND n.q != ? AND x.homonymie = 0 LIMIT 1",
                (e, q)).fetchone() is None]
            self.cache_noms[q] = {"tolerants": tolerants, "exacts": exacts}
        return self.cache_noms[q]

    def valeurs(self, q_sujet: int, relation: str, sauf: int | None = None) -> list[dict] | None:
        """Les valeurs vraies (éléments) du sujet pour la relation, sauf `sauf` (l'objet demandé) : [{qid, tolerants, exacts}] ; None si la
        relation n'a pas de propriété élément (une date) ou si le sujet n'a aucun fait dans la base (élément inconnu : le banc ne sait pas).
        Exemple : (94994 Bohdan Smoleń, « occupation », sauf 33999 actor) → [{qid: 12406482, tolerants: ["comedian"], …}, {qid: 177220,
        tolerants: ["singer"], …}, …]."""
        return self.valeurs_du_pid(q_sujet, self.pid(relation), sauf)

    def valeurs_du_pid(self, q_sujet: int, pid: int | None, sauf: int | None = None) -> list[dict] | None:
        """`valeurs`, la propriété donnée par son numéro (le jeu V2 la porte : « P106 »). Exemple : (2580792, 69, 13371) → [Rutgers…]."""
        if pid is None:
            return None
        if self.db.execute("SELECT 1 FROM fait WHERE q = ? LIMIT 1", (q_sujet,)).fetchone() is None:
            return None
        qs = []
        for (valeur,) in self.db.execute("SELECT valeur FROM fait WHERE q = ? AND pid = ? AND sorte = 'e'", (q_sujet, pid)):
            v = int(valeur)
            if v != sauf and v not in qs:
                qs.append(v)
        return [{"qid": v, **self.noms(v)} for v in qs]


def mots(nom: str) -> set[str]:
    """Les mots de contenu d'un nom, comme `banc_extracteur.mots_de_contenu` (sans les mots courants ni les chiffres romains)."""
    from mesures.banc_extracteur import mots_de_contenu
    return mots_de_contenu(nom)


def nomme_la_valeur(nom_valeur: str, nom_base: str, tolerant: bool) -> bool:
    """La valeur écrite dans la base (`nom_base`, une notion) est-elle cette valeur Wikidata, sous ce nom ?

    À quoi ça sert : classer une valeur de la base « autre valeur vraie ». La règle est plus stricte que la tolérance de « écrit juste »
    (`banc_extracteur.objet_apparente`) : un nom PLUS COURT que la valeur ne suffit jamais (« university » n'est pas « Harvard University »).
    Exemple : (« lawyer », « american lawyer », tolérant) → vrai ; (« Rutgers University », « rutgers university », tolérant) → vrai ;
    (« Harvard University », « university », tolérant) → faux ; (« actress », « pakistani television actress », exact) → faux ;
    (« American », « american », exact) → vrai.
    Ce qu'elle fait : vrai si les deux formes (`forme_du_titre`) sont égales ; sinon, pour un nom tolérant seulement, vrai si tous les mots de
    contenu de la valeur sont dans le nom de la base, avec au plus deux mots de plus, l'un des mots de la valeur ayant quatre lettres au
    moins, et pas deux numéros différents (« Henry III » / « henry iv »).
    """
    from mesures.banc_extracteur import numeros_differents
    if not nom_base:
        return False
    if forme_du_titre(nom_valeur) == forme_du_titre(nom_base):
        return True
    if not tolerant or numeros_differents(nom_valeur, nom_base):
        return False
    mv, mb = mots(nom_valeur), mots(nom_base)
    return bool(mv) and mv <= mb and len(mb - mv) <= 2 and any(len(m) >= 4 for m in mv)
