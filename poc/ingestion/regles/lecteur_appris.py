"""La règle du lecteur appris : les relations typées lues par le classifieur de `ingestion/lecteur.py` (PLAN-INTELLECT §8.3.2).

À quoi ça sert : les autres règles de ce dossier lisent l'arbre spaCy ; quand il casse ou que la tournure est inconnue, le fait n'est pas
écrit (22 % des faits de preuve du dev : `banc_extracteur.txt`, « non écrit »). Cette règle soumet au lecteur appris chaque paire (sujet,
objet) plausible de chaque phrase du paragraphe (`lecteur.candidats` : sujet = le titre ou un nom propre sujet, objet = un nom propre, une
date, un groupe nommé, un adjectif de nationalité), et écrit la relation prédite au-dessus de son seuil de confiance (calé pour une
précision ≥ 90 % sur la validation) **au format exact des règles existantes** (`ECRITURES`) : `direct{agent: X, patient: film}` pour director,
`parent{enfant: S, pere: X}` pour father, un lien `naissance` vers la date `d:…` pour date of birth, `lieu_naissance` / `nationalite` /
`pays` par les mêmes fonctions que `regles/lieux.py` (une graphie canonique, les autres en `alias`)…

Exemple : titre « Pervert! », « Pervert! is a 2005 comedy horror film directed by Jonathan Yudis. » → le lecteur dit « director » à 0,99 pour
(pervert, jonathan yudis) → `("direct", [("agent", "jonathan yudis"), ("patient", "pervert")], False)` ; « aucune » pour (pervert, 2005)
au-dessus du seuil ? non : la date 2005 est « publication date » à 0,97 → le lien `(pervert, publication, d:2005-00-00)`.

Le modèle : `poc/data/modeles/lecteur.pt` (ou `CORTEX_LECTEUR=<chemin>`), chargé à la première phrase dans chaque processus ouvrier de
l'ingestion, sur la carte si elle est là (`CORTEX_LECTEUR_APPAREIL=cpu` sinon) ; sans fichier, la règle n'écrit rien et le dit une fois.
Sous pytest, la règle est inactive sauf `CORTEX_LECTEUR` explicite ou `forcer_lecteur()` (les tests ne doivent pas dépendre du modèle sur
le disque). La mesure témoin : `CORTEX_SANS_LECTEUR=1 vers_takalaya.py …` ingère sans cette règle.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from cortex.extraction import Mot
from ingestion.dates import ROLE_MORT, ROLE_NAISSANCE, ROLE_PUBLICATION, ROLE_TEMPS
from ingestion.lecteur import AUCUNE, CHEMIN_MODELE_DEFAUT, RELATIONS_DATE, Lecteur, candidats
from ingestion.regles.lieux import (AUTRES_NOMS_DU_PAYS, PAYS_DE_L_ADJECTIF, ROLE_LIEU_MORT, ROLE_LIEU_NAISSANCE, ROLE_NATIONALITE,
                                    ROLE_PAYS, _liens_lieu, _liens_pays)
from ingestion.vers_takalaya import inscrire_regle

Evenement = tuple[str, list[tuple[str, str]], bool]
Lien = tuple[str, str, str]

RELATIONS_PAYS = frozenset({"country of citizenship", "country of origin", "country"})
ROLE_DU_PAYS = {"country of citizenship": ROLE_NATIONALITE, "country of origin": ROLE_PAYS, "country": ROLE_PAYS}
# relation → (verbe de l'événement, rôle du sujet, rôle de l'objet) : les mêmes têtes et rôles que `mesures/banc_extracteur.RELATIONS_TAKALAYA`
EVENEMENTS = {
    "director": ("direct", "patient", "agent"),
    "performer": ("perform", "patient", "agent"),
    "composer": ("compose", "patient", "agent"),
    "producer": ("produce", "patient", "agent"),
    "founded by": ("found", "patient", "agent"),
    "publisher": ("publish", "patient", "agent"),
    "father": ("parent", "enfant", "pere"),
    "mother": ("parent", "enfant", "mere"),
    "child": ("parent", "parent", "enfant"),
    "spouse": ("conjoint", "epoux", "epoux"),
    "sibling": ("frere_soeur", "membre", "membre"),
    "place of burial": ("bury", "patient", "lieu"),
    "educated at": ("study", "agent", "lieu"),
    "employer": ("work", "agent", "lieu"),
    "award received": ("win", "agent", "patient"),
    "cause of death": ("die", "agent", "cause"),
}
# relation de date → le rôle du lien `(sujet, rôle, d:…)`
ROLE_DE_LA_DATE = {"date of birth": ROLE_NAISSANCE, "date of death": ROLE_MORT, "publication date": ROLE_PUBLICATION, "inception": ROLE_TEMPS}
ROLE_DU_LIEU = {"place of birth": ROLE_LIEU_NAISSANCE, "place of death": ROLE_LIEU_MORT}
PAYS_CANONIQUE: dict[str, str] = {**{autre: pays for pays, autres in AUTRES_NOMS_DU_PAYS.items() for autre in autres}, **PAYS_DE_L_ADJECTIF}

_ETAT: dict = {"lecteur": None, "essaye": False, "force": None}


def forcer_lecteur(lecteur) -> None:
    """Impose le lecteur (un objet avec `lire(entrees) -> [(relation, confiance)]`) : pour les tests, qui ne lisent pas le disque."""
    _ETAT["force"] = lecteur


def lecteur_courant():
    """Le lecteur chargé une fois par processus ; `None` sans fichier de modèle (ou sous pytest sans `CORTEX_LECTEUR`)."""
    if _ETAT["force"] is not None:
        return _ETAT["force"]
    if _ETAT["essaye"]:
        return _ETAT["lecteur"]
    _ETAT["essaye"] = True
    chemin = os.environ.get("CORTEX_LECTEUR")
    if chemin is None:
        if "pytest" in sys.modules:
            return None
        chemin = CHEMIN_MODELE_DEFAUT
    if not Path(chemin).exists():
        print(f"  lecteur appris : pas de modèle à {chemin}, la règle n'écrit rien", file=sys.stderr)
        return None
    import torch
    torch.set_num_threads(2)   # six ouvriers d'ingestion sur la même machine : pas 80 fils chacun
    _ETAT["lecteur"] = Lecteur.charger(chemin)
    return _ETAT["lecteur"]


def pays_canonique(nom: str) -> str:
    """« american » → « united states » ; « u.s. » → « united states » ; « france » → « france »."""
    return PAYS_CANONIQUE.get(nom, nom)


def ecrire(relation: str, sujet: str, objet: str, nature: str, evenements: list[Evenement], liens: list[Lien]) -> None:
    """Ajoute à `evenements` et `liens` ce que la relation donne à écrire entre le sujet et l'objet, au format des règles existantes.

    Exemple : ("father", "xawery żuławski", "andrzej żuławski", "nom") → l'événement `("parent", [("enfant", "xawery żuławski"), ("pere",
    "andrzej żuławski")], False)` ; ("date of birth", "jason mewes", "d:1974-06-12", "date") → le lien `("jason mewes", "naissance",
    "d:1974-06-12")` ; ("country of citizenship", "jason mewes", "american", "pays") → `("jason mewes", "nationalite", "united states")` et
    `("united states", "alias", "american")` (par `lieux._liens_pays`). Rien si les natures ne vont pas (une date pour « father », un adjectif de
    pays pour « spouse », un nom propre pour « occupation »).
    """
    if sujet == objet or not sujet or not objet:
        return
    if (nature == "date") != (relation in RELATIONS_DATE):
        return
    if nature == "pays" and relation not in RELATIONS_PAYS:
        return
    if relation in RELATIONS_DATE:
        liens.append((sujet, ROLE_DE_LA_DATE[relation], objet))
    elif relation in RELATIONS_PAYS:
        if nature == "pays":
            _liens_pays([sujet], ROLE_DU_PAYS[relation], objet, liens)
        else:
            liens.append((sujet, ROLE_DU_PAYS[relation], pays_canonique(objet)))
    elif relation in ROLE_DU_LIEU:
        _liens_lieu([sujet], ROLE_DU_LIEU[relation], objet, liens)
    elif relation == "occupation":
        if nature == "groupe":
            liens.append((sujet, "identite", objet))
    elif relation in EVENEMENTS:
        verbe, role_sujet, role_objet = EVENEMENTS[relation]
        parties = [(role_sujet, sujet), (role_objet, objet)]
        if role_objet == "agent":          # l'agent d'abord, comme `regles/oeuvres.py` : `direct{agent: Y, patient: S}`
            parties.reverse()
        evenements.append((verbe, parties, False))


def regle(mots: list[Mot], titre: str | None) -> tuple[list[Evenement], list[Lien]]:
    """La règle inscrite dans `REGLES_RELATIONS` : les faits lus par le lecteur dans le paragraphe, dédoublonnés.

    Ce qu'elle fait : les candidats (`lecteur.candidats`), une prédiction par lot (`Lecteur.lire`, les seuils appliqués), `ecrire` pour chaque
    relation retenue. Rien sans lecteur.
    """
    lecteur = lecteur_courant()
    if lecteur is None:
        return [], []
    entrees = candidats(mots, titre, PAYS_DE_L_ADJECTIF)
    if not entrees:
        return [], []
    evenements: list[Evenement] = []
    liens: list[Lien] = []
    for e, (relation, _) in zip(entrees, lecteur.lire(entrees)):
        if relation != AUCUNE:
            ecrire(relation, e.infos["sujet"], e.infos["objet"], e.infos["nature"], evenements, liens)
    vus: set = set()
    uniques_e = []
    for ev in evenements:
        cle = (ev[0], tuple(ev[1]))
        if cle not in vus:
            vus.add(cle)
            uniques_e.append(ev)
    uniques_l = []
    for lien in liens:
        if lien not in vus and lien[0] != lien[2]:
            vus.add(lien)
            uniques_l.append(lien)
    return uniques_e, uniques_l


def _inscrire_partout(regle) -> None:
    """Inscrit la règle dans les DEUX copies de `vers_takalaya` quand il est lancé comme script (voir `regles/lieux._inscrire_partout`)."""
    inscrire_regle(regle)
    principal = sys.modules.get("__main__")
    if principal is not None and str(getattr(principal, "__file__", "")).endswith("vers_takalaya.py") and hasattr(principal, "inscrire_regle"):
        principal.inscrire_regle(regle)


if not os.environ.get("CORTEX_SANS_LECTEUR"):
    _inscrire_partout(regle)
