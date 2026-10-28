"""Les œuvres dans l'ingestion : « X is a 1991 documentary film by Y » — l'auteur d'une œuvre nommé sans verbe (correction de l'extracteur, §7.4).

À quoi ça sert : le répondeur composé (`intellect/compose.py`) lit le réalisateur d'un film dans l'événement `direct{agent: ?, patient: X}`,
l'interprète d'une chanson dans `perform{agent: ?, patient: X}`, l'auteur d'un livre dans `write{agent: ?, patient: X}`. Ces événements
viennent d'un verbe de la phrase (« directed by Y », par `entites.propager_sujet_relatives`). Quand la phrase n'a pas de verbe —
« Mysterion is a 1991 documentary film by Finnish directors Pirjo Honkasalo and Eira Mollberg », « A Yiddish World Remembered is a 2002
documentary by Andrew Goldberg » — l'extracteur général écrit `documentary film →moyen→ pirjo honkasalo` (un lien de profil sur le nom
commun « documentary film », partagé par tout le corpus), et rien ne relie l'œuvre à son auteur. Sur les contextes de 2Wiki, 89 des
1 831 réalisateurs « sans chemin » sont de cette forme (mesuré le 25 octobre 2026).

Ce que la règle écrit : pour la copule dont le sujet est un nom propre S et l'attribut un nom d'œuvre A portant un complément « by Y
(and Z) » : `direct{agent: Y, patient: S}` si A est un film (`FILMS`), `perform{agent: Y, patient: S}` si A est un enregistrement
(`ENREGISTREMENTS`), `write{agent: Y, patient: S}` si A est un écrit (`ECRITS`). Y est écrit sans ses qualificatifs de tête
(« finnish director pirjo honkasalo » → « pirjo honkasalo », si la fusion des noms propres ne l'a pas déjà fait).

Exemple : « Mysterion is a 1991 documentary film by Finnish directors Pirjo Honkasalo and Eira Mollberg … » (titre « Mysterion (film) »)
→ [("direct", [("agent", "pirjo honkasalo"), ("patient", "mysterion")], False), ("direct", [("agent", "eira mollberg"), ("patient",
"mysterion")], False)].
"""

from __future__ import annotations

import os
import sys

from cortex.extraction import Mot
from ingestion.dates import est_date
from ingestion.entites import PROFESSIONS, forme_du_titre
from ingestion.index_mots import dependants
from ingestion.vers_takalaya import inscrire_regle

FILMS = {"film", "movie", "documentary", "short", "feature", "serial", "miniseries", "anime", "cartoon", "telefilm"}
ENREGISTREMENTS = {"album", "song", "single", "ep", "record", "soundtrack", "track", "mixtape"}
ECRITS = {"novel", "book", "story", "poem", "play", "comic", "manga", "essay", "memoir", "biography", "autobiography", "novella"}
VERBE_PAR_OEUVRE = {**{m: "direct" for m in FILMS}, **{m: "perform" for m in ENREGISTREMENTS}, **{m: "write" for m in ECRITS}}

Evenement = tuple[str, list[tuple[str, str]], bool]


def _enfants(mots: list[Mot], k: int, relations: tuple[str, ...]) -> list[int]:
    """Les positions des mots gouvernés par `k` dont la relation est dans `relations`, dans l'ordre de la phrase (`ingestion.index_mots`)."""
    return dependants(mots, k, relations)


def _coordonnes(mots: list[Mot], k: int) -> list[int]:
    """`k` et la chaîne de ses coordonnés : « Pirjo Honkasalo and Eira Mollberg » → les deux positions."""
    sortie = [k]
    frontiere = [k]
    while frontiere:
        g = frontiere.pop()
        for c in _enfants(mots, g, ("conj",)):
            if c not in sortie:
                sortie.append(c)
                frontiere.append(c)
    return sortie


def sans_qualificatifs(base: str) -> str:
    """« finnish director pirjo honkasalo » → « pirjo honkasalo » ; « andrew goldberg » → inchangé. Les qualificatifs : `entites.PROFESSIONS`
    (nationalités, métiers) ; un nom ne se réduit jamais à rien."""
    morceaux = base.split(" ")
    while len(morceaux) > 1 and morceaux[0] in PROFESSIONS:
        morceaux = morceaux[1:]
    return " ".join(morceaux)


def regle(mots: list[Mot], titre: str | None) -> tuple[list[Evenement], list[tuple[str, str, str]]]:
    """La règle des œuvres : les événements `direct` / `perform` / `write` d'une phrase « S is a … <œuvre> by Y ». Aucun lien de profil.

    Ce qu'elle fait : pour chaque copule « be » ayant un sujet S (nsubj) nom propre ou égal au titre de l'article, et un attribut A (attr) dont le dernier mot de la base
    est dans `VERBE_PAR_OEUVRE` : les compléments « by » de A (relation prep, base « by »), leurs objets (pobj) noms propres et les
    coordonnés de ceux-ci → un événement par auteur ; une date n'est jamais un auteur ; un auteur égal au sujet est ignoré.
    """
    evenements: list[Evenement] = []
    vus: set[tuple[str, str]] = set()
    forme = forme_du_titre(titre) if titre else ""
    for c, copule in enumerate(mots):
        if copule.base != "be" or copule.categorie != "AUX":
            continue
        # le sujet : un nom propre, ou le titre de l'article même si l'analyse en fait un nom commun (« Mysterion is a … film »)
        sujet = next((s for s in _enfants(mots, c, ("nsubj",)) if not est_date(mots[s].base)
                      and (mots[s].categorie == "PROPN" or (forme and mots[s].base == forme))), None)
        if sujet is None:
            continue
        for a in _enfants(mots, c, ("attr",)):
            verbe = VERBE_PAR_OEUVRE.get(mots[a].base.split(" ")[-1])
            if verbe is None or mots[a].categorie != "NOUN":
                continue
            for prep in _enfants(mots, a, ("prep",)):
                if mots[prep].base != "by":
                    continue
                for q in _enfants(mots, prep, ("pobj",)):
                    for y in _coordonnes(mots, q):
                        if mots[y].categorie != "PROPN" or est_date(mots[y].base):
                            continue
                        auteur = sans_qualificatifs(mots[y].base)
                        if auteur == mots[sujet].base or len(auteur) < 3 or (verbe, auteur) in vus:
                            continue
                        vus.add((verbe, auteur))
                        evenements.append((verbe, [("agent", auteur), ("patient", mots[sujet].base)], False))
    return evenements, []


inscrire_regle(regle)

# Même palliatif que `parente.py` : lancé par son chemin, `vers_takalaya.py` vit sous le nom `__main__` avec sa propre liste de règles.
_script = sys.modules.get("__main__")
if _script is not None and hasattr(_script, "inscrire_regle") and getattr(_script, "__file__", "").endswith("vers_takalaya.py"):
    _script.inscrire_regle(regle)
