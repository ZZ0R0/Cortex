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

Les prédictions : la règle ne charge AUCUN modèle. La passe de lecture (`ingestion/passe_lecteur.py`, un seul processus sur la carte) a
prédit d'avance chaque candidat de chaque part d'analyse et écrit `lecteur/partNNNN.jsonl.gz` dans le dossier des parts (une ligne par candidat :
document, phrase, sujet, objet, relation, confiance, empreinte `lecteur.cle_entree`), et `lecteur/seuils.json`
(les seuils par relation du modèle). Pendant l'ingestion, la règle recalcule les candidats de son paragraphe (`lecteur.candidats`, sans
modèle), retrouve chaque prédiction par son empreinte dans le fichier de la part en cours (`vers_takalaya._CONTEXTE_INGESTION["part_en_cours"]`,
posé par l'ouvrier), applique le seuil de la relation et écrit. Sans fichier de prédictions pour la part, elle n'écrit rien et le dit une
fois par processus. Pourquoi : une copie du modèle sur la carte dans chacun des 12 ouvriers de l'ingestion a fait déborder les 16 Go de la
carte le 26 octobre 2026 (base Wikipédia-01, `CUDA out of memory`).
Sous pytest, la règle ne lit que ce que `forcer_lecteur()` lui donne (les tests ne dépendent pas des fichiers du disque). La mesure témoin : `CORTEX_SANS_LECTEUR=1 vers_takalaya.py …` ingère sans cette règle.
"""

from __future__ import annotations

import gzip
import json
import os
import sys
from pathlib import Path

from cortex.extraction import Mot
from ingestion.dates import MOIS, ROLE_MORT, ROLE_NAISSANCE, ROLE_PUBLICATION, ROLE_TEMPS
from ingestion.lecteur import AUCUNE, RELATIONS_DATE, candidats, cle_entree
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

# les prédictions vont dans un SOUS-DOSSIER des parts : `parallele.parts_analysees` lit `part*.gz` dans le dossier même, et y prendrait
# un `part0000.lecteur.jsonl.gz` pour une part d'analyse (constaté le 26 octobre 2026 : 1 024 « parts » au lieu de 512)
DOSSIER_PREDICTIONS = "lecteur"             # <dossier des parts>/lecteur/part0007.jsonl.gz
FICHIER_SEUILS = "seuils.json"              # <dossier des parts>/lecteur/seuils.json : {"modele": …, "seuils": {relation: seuil}, "parts": …}

_ETAT: dict = {"force": None, "part": None, "predictions": None, "dits": set()}


def chemin_predictions(part: Path | str) -> Path:
    """Le fichier de prédictions d'une part d'analyse : `…/2wiki-contextes/part0007.gz` → `…/2wiki-contextes/lecteur/part0007.jsonl.gz`."""
    part = Path(part)
    return part.parent / DOSSIER_PREDICTIONS / (part.name.removesuffix(".gz") + ".jsonl.gz")


class PredictionsDuLecteur:
    """Les prédictions d'une part, retrouvées par empreinte, avec les seuils par relation : l'objet que la règle interroge.

    À quoi ça sert : rendre à la règle, pour chaque candidat de son paragraphe, ce que le lecteur a dit pendant la passe de lecture.
    Exemple : `PredictionsDuLecteur({"cle1": ("director", 0.99)}, {"director": 0.29}).lire([e])` avec `cle_entree(e) == "cle1"` →
    `[("director", 0.99)]` ; à 0,20 de confiance → `[("aucune", 0.20)]` ; un candidat sans prédiction → `[("aucune", 0.0)]`, compté dans
    `manquants` (et gardé dans `manquantes` si `noter_manquantes` : c'est ce que la passe prédit à son second tour).
    Ce qu'elle fait : `lire` cherche l'empreinte, compare la confiance au seuil de la relation (2,0 pour une relation sans seuil : jamais
    écrite).
    """

    def __init__(self, par_cle: dict[str, tuple[str, float]], seuils: dict[str, float], noter_manquantes: bool = False) -> None:
        self.par_cle = par_cle
        self.seuils = seuils
        self.noter_manquantes = noter_manquantes
        self.manquantes: dict[str, object] = {}
        self.trouves = 0
        self.manquants = 0

    @staticmethod
    def lire_fichier(chemin: Path | str) -> dict[str, tuple[str, float]]:
        """Le fichier `lecteur/partNNNN.jsonl.gz` → {empreinte: (relation, confiance)}."""
        par_cle: dict[str, tuple[str, float]] = {}
        with gzip.open(chemin, "rt", encoding="utf-8") as f:
            for ligne in f:
                d = json.loads(ligne)
                par_cle[d["cle"]] = (d["relation"], float(d["confiance"]))
        return par_cle

    def lire(self, entrees: list) -> list[tuple[str, float]]:
        sortie = []
        for e in entrees:
            cle = cle_entree(e)
            trouve = self.par_cle.get(cle)
            if trouve is None:
                self.manquants += 1
                if self.noter_manquantes and cle not in self.manquantes:
                    self.manquantes[cle] = e
                sortie.append((AUCUNE, 0.0))
                continue
            self.trouves += 1
            relation, confiance = trouve
            if relation != AUCUNE and confiance < self.seuils.get(relation, 2.0):
                relation = AUCUNE
            sortie.append((relation, confiance))
        return sortie


def forcer_lecteur(lecteur) -> None:
    """Impose la source des prédictions (un objet avec `lire(entrees) -> [(relation, confiance)]`, seuils appliqués) : pour les tests, et
    pour la passe de lecture qui collecte les candidats. `None` rend la main aux fichiers de prédictions."""
    _ETAT["force"] = lecteur


def _dire_une_fois(message: str) -> None:
    if message not in _ETAT["dits"]:
        _ETAT["dits"].add(message)
        print(f"  lecteur appris : {message}", file=sys.stderr)


def part_en_cours() -> str | None:
    """La part d'analyse que l'ouvrier de l'ingestion est en train de lire : `_CONTEXTE_INGESTION["part_en_cours"]` du module
    `vers_takalaya` qui tourne — celui importé comme `ingestion.vers_takalaya`, ou le script lui-même (`__main__`, quand
    `vers_takalaya.py` est lancé directement : ses ouvriers exécutent la copie `__main__`)."""
    for nom in ("__main__", "ingestion.vers_takalaya"):
        module = sys.modules.get(nom)
        contexte = getattr(module, "_CONTEXTE_INGESTION", None) if module is not None else None
        if contexte and contexte.get("part_en_cours"):
            return contexte["part_en_cours"]
    return None


def seuils_du_dossier(dossier: Path) -> dict[str, float] | None:
    """Les seuils par relation écrits par la passe de lecture dans `<dossier des parts>/lecteur/seuils.json` ; `None` sans fichier."""
    chemin = dossier / DOSSIER_PREDICTIONS / FICHIER_SEUILS
    if not chemin.exists():
        return None
    return {r: float(v) for r, v in json.loads(chemin.read_text(encoding="utf-8"))["seuils"].items()}


def lecteur_courant():
    """La source des prédictions pour le paragraphe en cours : l'objet forcé s'il y en a un ; sinon les prédictions de la part en cours,
    lues une fois par part ; `None` (la règle n'écrit rien, dit une fois) hors d'un ouvrier d'ingestion ou sans fichier."""
    if _ETAT["force"] is not None:
        return _ETAT["force"]
    part = part_en_cours()
    if part is None:
        _dire_une_fois("pas de part d'analyse en cours (ingestion séquentielle ?) : la règle n'écrit rien")
        return None
    if part != _ETAT["part"]:
        precedentes = _ETAT["predictions"]
        if precedentes is not None and precedentes.manquants:   # la passe n'a pas vu ce que l'ingestion demande : à dire, pas à taire
            print(f"  lecteur appris : {Path(_ETAT['part']).name} : {precedentes.manquants:,} candidats sans prédiction sur "
                  f"{precedentes.manquants + precedentes.trouves:,} (relancer passe_lecteur.py)", file=sys.stderr)
        _ETAT["part"], _ETAT["predictions"] = part, None
        fichier = chemin_predictions(part)
        seuils = seuils_du_dossier(Path(part).parent)
        if fichier.exists() and seuils is not None:
            _ETAT["predictions"] = PredictionsDuLecteur(PredictionsDuLecteur.lire_fichier(fichier), seuils)
        else:
            _dire_une_fois(f"pas de prédictions dans {Path(part).parent} (lancer ingestion/passe_lecteur.py) : la règle n'écrit rien")
    return _ETAT["predictions"]


def pays_canonique(nom: str) -> str:
    """« american » → « united states » ; « u.s. » → « united states » ; « france » → « france »."""
    return PAYS_CANONIQUE.get(nom, nom)


def ecrire(relation: str, sujet: str, objet: str, nature: str, evenements: list[Evenement], liens: list[Lien]) -> None:
    """Ajoute à `evenements` et `liens` ce que la relation donne à écrire entre le sujet et l'objet, au format des règles existantes.

    Exemple : ("father", "xawery żuławski", "andrzej żuławski", "nom") → l'événement `("parent", [("enfant", "xawery żuławski"), ("pere",
    "andrzej żuławski")], False)` ; ("date of birth", "jason mewes", "d:1974-06-12", "date") → le lien `("jason mewes", "naissance",
    "d:1974-06-12")` ; ("country of citizenship", "jason mewes", "american", "pays") → `("jason mewes", "nationalite", "united states")` et
    `("united states", "alias", "american")` (par `lieux._liens_pays`). Rien si les natures ne vont pas (une date pour « father », un adjectif de
    pays pour « spouse », un nom propre pour « occupation »), ni un lieu de naissance ou de mort qui est un nom de mois. (Une nationalité
    restreinte aux pays connus, `lieux.PAYS`, a été essayée le 26 octobre 2026 : 143 faits justes de moins pour 15 faux de moins — retirée.)
    """
    if sujet == objet or not sujet or not objet:
        return
    if (nature == "date") != (relation in RELATIONS_DATE):
        return
    if nature == "pays" and relation not in RELATIONS_PAYS:
        return
    if relation in ROLE_DU_LIEU and objet in MOIS:
        return   # « born in October 1952 » mal découpé : « october » n'est pas un lieu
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

    Ce qu'elle fait : les candidats (`lecteur.candidats`), leurs prédictions retrouvées dans le fichier de la part (`lecteur_courant().lire`,
    les seuils appliqués), `ecrire` pour chaque relation retenue. Rien sans prédictions.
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
        o = e.infos["position_objet"]
        if relation in ROLE_DU_LIEU and o > 0 and mots[o - 1].base in ("bear", "born") and mots[o - 1].forme.lower() == "born":
            continue   # « Dany Boon (born Daniel Faid Hamidou; …) » : le nom de naissance, pas le lieu (qui vient après « in »)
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
