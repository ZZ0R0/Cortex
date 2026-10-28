"""La règle du lecteur au niveau du paragraphe : les faits que `ingestion/lecteur_paragraphe.py` a lus dans l'article entier (PLAN §8.8 étape 3).

À quoi ça sert : le lecteur par phrase (`regles/lecteur_appris.py`) ne voit une relation que si le sujet et l'objet sont deux mots d'une même
phrase analysée ; « This film was written by Nino Stresa and directed by Giuseppe Vari » (le titre n'y est pas écrit) ou « born in Santa Cruz
Department, Bolivia » (un seul mot collé) lui échappent. Le lecteur au niveau du paragraphe a regroupé les mentions du texte en entités et dit
les faits entre entités ; sur dev, F1 0,814 contre 0,674 (§7.4). Cette règle écrit ses faits dans la base, au format des règles existantes :
elle passe par `lecteur_appris.ecrire` (mêmes verbes, rôles et liens que le banc lit : `mesures/banc_extracteur.RELATIONS_TAKALAYA`).

Exemple : article « Il ladro di Bagdad (film) », fait lu (titre, director, « Giuseppe Vari », 0,98 ≥ seuil 0,51) → l'événement
`direct{agent: giuseppe vari, patient: il ladro di bagdad}` ; `vers_takalaya.operations_a_la_cle` remplace ensuite la forme du titre par la
clé de l'article quand elle est partagée (« fame » → « fame (1936 film) »).

L'écriture des noms : le titre (l'entité 0, ou une entité dont le nom s'écrit comme le titre) → `forme_du_titre(titre)` ; une autre entité →
son nom représentant (la mention la plus longue) sous la forme de `forme_du_titre`, rattaché au titre de son article par `identite.py` quand
l'identité tranche (« king edward iv of england » → « edward iv of england », la graphie lue en `alias`) ; une date → `d:AAAA-MM-JJ` ; un
adjectif de pays pour une nationalité ou un pays (« American ») → `lieux._liens_pays` par `ecrire`. Les filtres de nom du lecteur par phrase
s'appliquent (`objet_compatible`, `parente_possible`, le sexe du prénom pour father / mother, `est_un_lieu`) ; ceux qui lisent les mots
autour (« his son » avant l'objet) ne s'appliquent pas : ce lecteur a lu la phrase lui-même.

Les prédictions : aucun modèle ici. `ingestion/passe_lecteur_paragraphe.py` a écrit `lecteur_paragraphe/partNNNN.jsonl.gz` (un document par
ligne, retrouvé par son titre dans la part en cours) et `lecteur_paragraphe/seuils.json` (seuils par relation, précision de validation,
schéma du modèle). Le lecteur V2 (PLAN §8.16) écrit dans un autre sous-dossier (`lecteur_paragraphe_v2`), lu par défaut quand il existe
(`dossier_des_predictions` ; `CORTEX_LECTEUR_PARAGRAPHE_DOSSIER=lecteur_paragraphe` redonne le témoin V1) ; ses 74 relations nouvelles
s'écrivent par `ROLES_V2`.

Les deux lecteurs ensemble (`CORTEX_LECTEURS`) : « phrase » (le témoin : cette règle n'écrit rien), « paragraphe » (le lecteur par phrase
n'écrit rien), « union » (chacun écrit tout), « arbitrage » (une relation dont la précision de validation du paragraphe est ≥ 90 % sur au
moins `JUGES_MINIMUM` paires est écrite par lui seul, les autres par le lecteur par phrase seul) ; sans variable : `MODE_PAR_DEFAUT`.
Cette règle ne sert pas à `entites.ramener_references` (« his father » → le père lu avant) : ses faits ne dépendent pas des mots, et les
changer changerait les candidats du lecteur par phrase, prédits d'avance (`sans_references`).
"""

from __future__ import annotations

import gzip
import json
import os
import re
import sys
from pathlib import Path

from cortex.extraction import Mot
from ingestion.entites import forme_du_titre
from ingestion.regles.lecteur_appris import (ROLE_DU_LIEU, RELATIONS_PAYS, _dire_une_fois, ecrire, est_un_lieu, objet_compatible,
                                             parente_possible, part_en_cours, sexe_du_nom)
from ingestion.regles.lieux import PAYS_DE_L_ADJECTIF
from ingestion.vers_takalaya import ROLE_ALIAS, inscrire_regle

Evenement = tuple[str, list[tuple[str, str]], bool]
Lien = tuple[str, str, str]

DOSSIER = "lecteur_paragraphe"                             # les prédictions du lecteur V1
DOSSIER_V2 = "lecteur_paragraphe_v2"                       # celles du lecteur V2 : le défaut quand la source les a (PLAN §8.16)
VARIABLE_DOSSIER = "CORTEX_LECTEUR_PARAGRAPHE_DOSSIER"     # forcer un sous-dossier (le témoin V1 : lecteur_paragraphe)
FICHIER_SEUILS = "seuils.json"

# ── les relations que seul le lecteur V2 écrit (PLAN §8.16) : relation → (« lien », rôle, rôle inverse ou None) ou (« evenement », verbe,
# rôle du sujet, rôle de l'objet). Le lien va du sujet à l'objet (`S →rôle→ O`) ; le rôle inverse, quand il y en a un, écrit aussi
# `O →inverse→ S` (« contains the administrative territorial entity » : S contient O, et O est `dans` S, l'englobant que le banc et la
# couverture remontent déjà). Une relation de date écrit `S →rôle→ d:AAAA-MM-JJ`, une valeur `S →rôle→ <chiffres>`. Les 26 relations du
# lecteur V1 gardent l'écriture de `lecteur_appris.ecrire`, sauf occupation (`ecrire` ne l'écrit que pour un groupe nominal) : ici
# `S →identite→ métier`, la relation de définition « S est un N » que l'extraction écrit déjà (`cortex/extraction.py`, `cop_sujet`).
ROLES_V2: dict[str, tuple] = {
    "occupation": ("lien", "identite", None), "instance of": ("lien", "identite", None), "subclass of": ("lien", "identite", None),
    "located in the administrative territorial entity": ("lien", "dans", None),
    "contains the administrative territorial entity": ("lien", "contient", "dans"), "contains settlement": ("lien", "contient", "dans"),
    "has part(s)": ("lien", "comprend", "partie_de"), "part of": ("lien", "partie_de", None),
    "member of sports team": ("lien", "equipe", None), "taxon rank": ("lien", "rang_taxon", None), "sport": ("lien", "sport", None),
    "genre": ("lien", "genre", None), "cast member": ("evenement", "star", "patient", "agent"),
    "position played on team / speciality": ("lien", "poste", None), "position held": ("lien", "fonction", None),
    "location": ("lien", "situe", None), "parent taxon": ("lien", "taxon_parent", None), "participant in": ("lien", "participe", None),
    "member of political party": ("lien", "parti", None), "point in time": ("lien", "moment", None),
    "field of work": ("lien", "domaine", None), "shares border with": ("lien", "voisin", "voisin"),
    "headquarters location": ("lien", "siege", None), "form of creative work": ("lien", "forme", None),
    "member of": ("lien", "membre_de", None), "record label": ("lien", "label", None), "country for sport": ("lien", "pays_sportif", None),
    "author": ("evenement", "write", "patient", "agent"), "screenwriter": ("evenement", "write", "patient", "agent"),
    "creator": ("evenement", "create", "patient", "agent"), "named after": ("lien", "nomme_d_apres", None),
    "work location": ("lien", "lieu_travail", None), "participated in conflict": ("lien", "conflit", None),
    "heritage designation": ("lien", "classement", None), "start of work period": ("lien", "debut", None),
    "operator": ("lien", "exploitant", None), "population": ("lien", "population", None), "league or competition": ("lien", "ligue", None),
    "start time": ("lien", "debut", None), "historic county": ("lien", "comte_historique", None), "owned by": ("lien", "proprietaire", None),
    "instrument": ("lien", "instrument", None), "date of official opening": ("lien", "ouverture", None),
    "residence": ("lien", "residence", None), "end time": ("lien", "fin", None), "platform": ("lien", "plateforme", None),
    "military branch": ("lien", "armee", None), "languages spoken, written or signed": ("lien", "langue_de", None),
    "original broadcaster": ("lien", "diffuseur", None), "notable work": ("lien", "oeuvre_notable", None),
    "main subject": ("lien", "sujet", None), "applies to jurisdiction": ("lien", "juridiction", None),
    "sports discipline competed in": ("lien", "discipline", None), "place of publication": ("lien", "lieu_publication", None),
    "sports season of league or competition": ("lien", "saison_de", None), "part of the series": ("lien", "serie", None),
    "manufacturer": ("lien", "fabricant", None), "single taken from the album or EP": ("lien", "extrait_de", None),
    "connecting line": ("lien", "ligne", None), "location of formation": ("lien", "lieu_formation", None),
    "religion or worldview": ("lien", "religion", None), "follows": ("lien", "suit", None), "distributed by": ("lien", "distributeur", None),
    "developer": ("lien", "developpeur", None), "capital": ("lien", "capitale", None), "mouth of the watercourse": ("lien", "embouchure", None),
    "writing language": ("lien", "langue_de", None), "has use": ("lien", "usage", None),
    "dissolved, abolished or demolished": ("lien", "fin", None), "located in/on physical feature": ("lien", "situe_sur", None),
    "significant event": ("lien", "evenement_notable", None), "competition class": ("lien", "categorie", None),
    "student of": ("lien", "eleve_de", None), "different from": ("lien", "different_de", None), "facet of": ("lien", "facette_de", None),
}


def dossier_des_predictions(part: str | Path | None = None) -> str:
    """Le sous-dossier des parts où lire les prédictions : `CORTEX_LECTEUR_PARAGRAPHE_DOSSIER` s'il est posé (« lecteur_paragraphe » : le
    témoin V1) ; sinon `DOSSIER_V2` quand la passe du lecteur V2 a été faite pour la source de `part` (son `seuils.json` existe) — le
    défaut depuis le 27 octobre 2026 (PLAN §8.16) ; sinon `DOSSIER` (une source que le lecteur V2 n'a pas encore lue : 2wiki-tout,
    wikipedia). Exemple : part …/analyse/wikidata-test/part0007.gz, sans variable → « lecteur_paragraphe_v2 »."""
    force = os.environ.get(VARIABLE_DOSSIER, "").strip()
    if force:
        return force
    if part is not None and (Path(part).parent / DOSSIER_V2 / FICHIER_SEUILS).exists():
        return DOSSIER_V2
    return DOSSIER
MODES = ("phrase", "paragraphe", "union", "arbitrage", "priorite")
MODE_PAR_DEFAUT = "union"
JUGES_MINIMUM = 30
PRECISION_MINIMUM = 0.90

_ETAT: dict = {"part": None, "documents": None, "seuils": None, "precisions": None, "force": None, "schema": None, "dossier_seuils": None}


def mode() -> str:
    """Le mode des deux lecteurs : `CORTEX_LECTEURS` s'il est l'un de `MODES`, sinon `MODE_PAR_DEFAUT`."""
    choix = os.environ.get("CORTEX_LECTEURS", "").strip().lower()
    return choix if choix in MODES else MODE_PAR_DEFAUT


def relations_du_paragraphe(precisions: dict) -> set[str]:
    """Les relations confiées au lecteur au niveau du paragraphe en mode « arbitrage » : précision de validation ≥ `PRECISION_MINIMUM` sur au
    moins `JUGES_MINIMUM` paires. Exemple : director {0,986, 2 318} → oui ; producer {1,0, 6} → non (trop peu de paires pour le dire)."""
    return {r for r, x in precisions.items() if x.get("juges", 0) >= JUGES_MINIMUM and x.get("precision", 0.0) >= PRECISION_MINIMUM}


def cases_du_paragraphe(titre: str | None) -> set[tuple[str, str]]:
    """Les cases (sujet écrit, relation) que le lecteur au niveau du paragraphe remplit dans le document de ce titre, au-dessus des seuils ;
    le sujet sous sa forme (`forme_du_titre`) — celle du titre pour l'entité 0. Exemple : article « Mario Bava », faits (titre, father,
    Eugenio Bava) et (titre, child, Lamberto Bava) → {(mario bava, father), (mario bava, child)}."""
    document = document_courant(titre) if titre else None
    if document is None:
        return set()
    cle = (titre, id(document))
    if _ETAT.get("cases_cle") != cle:
        seuils = _ETAT["seuils"] or {}
        forme = forme_du_titre(titre)
        cases = set()
        for sujet, relation, _, _, confiance in document["faits"]:
            if confiance >= seuils.get(relation, 2.0):
                s = forme if sujet == "titre" or est_le_titre(sujet, titre) else forme_du_titre(sujet)
                cases.add((s, relation))
                if relation in ("father", "mother"):        # le sexe du prénom peut changer l'une en l'autre à l'écriture
                    cases.add((s, "mother" if relation == "father" else "father"))
        _ETAT["cases_cle"], _ETAT["cases"] = cle, cases
    return _ETAT["cases"]


def ecrit_par_la_phrase(relation: str, sujet: str | None = None, titre: str | None = None) -> bool:
    """Le lecteur par phrase peut-il écrire ce fait (appelée par `lecteur_appris.regle`) ? Non en mode « paragraphe » ; non en mode
    « arbitrage » pour une relation confiée au paragraphe ; non en mode « priorite » quand le paragraphe remplit déjà la case (sujet,
    relation) dans ce document (`cases_du_paragraphe`) — le lecteur par phrase ne comble que les cases vides ; oui sinon.
    Exemple (mode « priorite ») : le paragraphe a écrit (mario bava, father, eugenio bava) ; le lecteur par phrase lit « his son, Lamberto
    Bava » comme father → refusé ; il lit la date de mort que le paragraphe n'a pas → écrite."""
    m = mode()
    if m == "paragraphe":
        return False
    if m == "priorite":
        return sujet is None or (sujet, relation) not in cases_du_paragraphe(titre)
    if m == "arbitrage":
        _charger_seuils_si_besoin()
        return relation not in relations_du_paragraphe(_ETAT["precisions"] or {})
    return True


def forcer_documents(documents: dict[str, dict] | None, seuils: dict[str, float] | None = None, precisions: dict | None = None,
                     schema: str = "v1") -> None:
    """Pour les tests : les documents (titre → {"faits": …}), les seuils, les précisions et le schéma du modèle (« v1 », « v2 »), au lieu
    des fichiers. `None` rend la main."""
    _ETAT["force"] = None if documents is None else (documents, seuils or {}, precisions or {}, schema)


def _charger_seuils_si_besoin() -> None:
    if _ETAT["force"] is not None:
        _ETAT["seuils"], _ETAT["precisions"], _ETAT["schema"] = _ETAT["force"][1], _ETAT["force"][2], _ETAT["force"][3]
        return
    if _ETAT["seuils"] is not None:
        return
    part = part_en_cours()
    if part is None:
        return
    chemin = Path(part).parent / dossier_des_predictions(part) / FICHIER_SEUILS
    if chemin.exists():
        d = json.loads(chemin.read_text(encoding="utf-8"))
        _ETAT["seuils"], _ETAT["precisions"] = d.get("seuils", {}), d.get("precision_validation", {})
        _ETAT["schema"] = d.get("schema", "v1")


def document_courant(titre: str | None) -> dict | None:
    """Le document de la part en cours qui porte ce titre (le fichier de la part lu une fois par part), ou `None`."""
    if _ETAT["force"] is not None:
        _charger_seuils_si_besoin()
        return _ETAT["force"][0].get(titre)
    part = part_en_cours()
    if part is None:
        _dire_une_fois("lecteur au niveau du paragraphe : pas de part d'analyse en cours : la règle n'écrit rien")
        return None
    if part != _ETAT["part"]:
        _ETAT["part"], _ETAT["documents"] = part, {}
        if _ETAT["dossier_seuils"] != Path(part).parent:   # les seuils du dossier de CETTE part, pas ceux d'une source lue avant (ou forcés)
            _ETAT["seuils"], _ETAT["dossier_seuils"] = None, Path(part).parent
        _charger_seuils_si_besoin()
        fichier = Path(part).parent / dossier_des_predictions(part) / (Path(part).name.removesuffix(".gz") + ".jsonl.gz")
        if fichier.exists():
            with gzip.open(fichier, "rt", encoding="utf-8") as f:
                for ligne in f:
                    d = json.loads(ligne)
                    _ETAT["documents"].setdefault(d["titre"], d)
        else:
            _dire_une_fois(f"lecteur au niveau du paragraphe : pas de prédictions dans {fichier.parent} (lancer passe_lecteur_paragraphe.py)")
    return _ETAT["documents"].get(titre) if titre else None


def est_le_titre(nom: str, titre: str) -> bool:
    """Un nom qui s'écrit comme le titre : entier, sans la parenthèse, avant la virgule. Exemple : (« John Tuchet », « John Tuchet, 6th Baron
    Audley ») → vrai ; (« Rush », « Rush (1991 film) ») → vrai ; (« Lamberto Bava », « Mario Bava ») → faux."""
    def cle(x: str) -> str:
        return " ".join(re.sub(r"[^\w\s]", " ", x.lower()).split())
    sans = re.sub(r"\s*\([^)]*\)\s*$", "", titre)
    return cle(nom) in {cle(titre), cle(sans), cle(sans.split(",")[0])}


def nom_ecrit(nom: str, titre: str | None, liens: list[Lien]) -> str:
    """Le nœud d'un nom d'entité : sa forme (`forme_du_titre`), rattachée au titre de son article par l'identité quand elle tranche, la
    graphie lue en `alias` depuis la canonique. Exemple : « King Edward IV of England » → « edward iv of england » et le lien
    (edward iv of england, alias, king edward iv of england) ; « Giuseppe Vari » sans article → « giuseppe vari »."""
    forme = forme_du_titre(nom)
    try:
        from ingestion import identite
        index = identite.index_courant()
    except Exception:   # noqa: BLE001 — sans index, la forme lue
        index = None
    if index is None or not forme:
        return forme
    r = identite.rattacher_detail(forme, index, titre)
    if r.canonique and r.canonique != forme:
        liens.append((r.canonique, ROLE_ALIAS, forme))
        return r.canonique
    return forme


def sexe_dans_le_paragraphe(mots: list[Mot], objet: str) -> str | None:
    """Le sexe d'un parent lu, d'après les mots autour de ses mentions (`voisinage.sexe_par_le_voisinage`), quand toutes les mentions qui en
    disent quelque chose s'accordent. Exemple : « Angela de' Rossi » dans « He was the son of Angela de' Rossi and her second husband
    Alessandro Vitelli » → « f ». Rien si aucune ne dit rien, si elles se contredisent, ou avec `CORTEX_SANS_CORRECTION=voisinage_sexe`."""
    from cortex.comptage import correction_active
    from ingestion.regles import voisinage as v
    if not correction_active("voisinage_sexe"):
        return None
    sexes = {v.sexe_par_le_voisinage(mots, g[0]) for g in v.mentions_du_nom(mots, objet)} - {None}
    return sexes.pop() if len(sexes) == 1 else None


def contredit_dans_le_paragraphe(relation: str, mots: list[Mot], objet: str, sujet: str) -> bool:
    """Le fait lu (sujet, relation, objet) est-il contredit par TOUTES les mentions de l'objet dans le paragraphe (`voisinage.py`) ?

    À quoi ça sert : ce lecteur dit ses faits sans positions ; sur la base canonique du 26 octobre 2026 il écrivait père « baldwin iv count
    of hainaut » pour Alix de Montmorency (« Laurette, daughter of Baldwin IV, Count of Hainaut » : le père de la mère), lieu de mort « paris »
    pour George Gershwin (« An American in Paris ») et « london » pour Gerald Ames (« born in Blackheath, London ») — 73 faits de lieu de mort
    faux du banc venaient de lui seul. Exemple : ("place of death", mots de l'article George Gershwin, "Paris", "george gershwin") → vrai.
    Ce qu'elle fait : retrouve les mentions de l'objet (`voisinage.mentions_du_nom`) ; father / mother : chacune est le parent d'un autre
    ou accolée à une autre parenté ; director : chacune suit une autre fonction (« starring ») ; place of death : aucune n'est dans une
    phrase qui parle de mort (pas place of birth : voir `lecteur_appris.contredit_par_le_voisinage`). Sans mention retrouvée, rien n'est contredit. Mêmes témoins que
    `lecteur_appris.contredit_par_le_voisinage`.
    """
    from cortex.comptage import correction_active
    from ingestion.regles import voisinage as v
    if relation in ("father", "mother") and correction_active("voisinage_parente"):
        return v.toutes_les_mentions(mots, objet, lambda k: v.parent_d_un_autre(mots, k, sujet) or v.autre_parente(mots, k) is not None)
    if relation == "director" and correction_active("voisinage_realisateur"):
        return v.toutes_les_mentions(mots, objet, lambda k: v.autre_fonction_que_realiser(mots, k) is not None)
    if relation == "place of death" and correction_active("voisinage_lieu"):
        return v.toutes_les_mentions(mots, objet, lambda k: not v.phrase_parle_de(mots, k, v.MOTS_DE_MORT))
    return False


def regle(mots: list[Mot], titre: str | None) -> tuple[list[Evenement], list[Lien]]:
    """La règle inscrite dans `REGLES_RELATIONS` : les faits du document au-dessus de leur seuil, écrits, dédoublonnés ; rien en mode
    « phrase », sans prédictions, ou pour une relation confiée au lecteur par phrase (mode « arbitrage »)."""
    m = mode()
    if m == "phrase" or not titre:
        return [], []
    document = document_courant(titre)
    if document is None:
        return [], []
    seuils = _ETAT["seuils"] or {}
    confiees = relations_du_paragraphe(_ETAT["precisions"] or {}) if m == "arbitrage" else None
    forme = forme_du_titre(titre)
    evenements: list[Evenement] = []
    liens: list[Lien] = []
    for sujet, relation, objet, genre, confiance in document["faits"]:
        if confiance < seuils.get(relation, 2.0) or (confiees is not None and relation not in confiees):
            continue
        de_l_article = sujet == "titre" or est_le_titre(sujet, titre)
        s = forme if de_l_article else nom_ecrit(sujet, titre, liens)
        if _ETAT.get("schema") == "v2" and relation in ROLES_V2:
            ecrire_v2(relation, s, objet, genre, titre, forme, evenements, liens)
            continue
        if genre == "date":
            from jeux.supervision_distante import base_de_date   # ici : `supervision_distante` importe `regles.lieux`, donc ce paquet
            o, nature = base_de_date(objet), "date"
            if not o:
                continue
        elif relation in RELATIONS_PAYS and objet.lower() in PAYS_DE_L_ADJECTIF:
            o, nature = objet.lower(), "pays"
        else:
            o, nature = (forme if est_le_titre(objet, titre) else nom_ecrit(objet, titre, liens)), "nom"
        if not s or not o or s == o or not objet_compatible(relation, o):
            continue
        if relation in ("father", "mother", "child") and not parente_possible(relation, s, o, de_l_article):
            continue
        if relation in ("father", "mother"):
            sexe = sexe_du_nom(o) or sexe_dans_le_paragraphe(mots, objet)
            relation = "mother" if sexe == "f" else "father" if sexe == "m" else relation
        if relation in ROLE_DU_LIEU and not est_un_lieu(o):
            continue
        if genre != "date" and contredit_dans_le_paragraphe(relation, mots, objet, s):
            continue
        ecrire(relation, s, o, nature, evenements, liens)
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


def ecrire_v2(relation: str, s: str, objet: str, genre: str, titre: str, forme: str, evenements: list[Evenement], liens: list[Lien]) -> None:
    """L'écriture d'une relation de `ROLES_V2` : la date en `d:AAAA-MM-JJ`, la valeur en chiffres, un nom par `nom_ecrit` (le titre s'il
    s'écrit comme lui). Exemple : (« contains the administrative territorial entity », « clark county nevada », « Mesquite », « nom ») →
    les liens (clark county nevada, contient, mesquite) et (mesquite, dans, clark county nevada) ; (« population », « mesquite », « 15,276 »,
    « valeur ») → (mesquite, population, 15276) ; (« cast member », film, « Toshiro Mifune ») → `star{agent: toshiro mifune, patient: film}`.
    Rien si la nature de l'objet ne va pas avec la relation (une date pour un rôle de nom), ni un objet vide ou égal au sujet."""
    from ingestion.lecteur_paragraphe import RELATIONS_V2_DATE, RELATIONS_V2_VALEUR
    if (genre == "date") != (relation in RELATIONS_V2_DATE) or (genre == "valeur") != (relation in RELATIONS_V2_VALEUR):
        return
    if genre == "date":
        from jeux.supervision_distante import base_de_date
        o = base_de_date(objet)
    elif genre == "valeur":
        o = re.sub(r"[^\d.]", "", objet).strip(".")
    elif relation in ("occupation", "instance of", "subclass of"):
        o = " ".join(re.sub(r"[^\w\s'-]", " ", objet.lower()).split())    # un nom commun : « politician », « village »
    else:
        o = forme if est_le_titre(objet, titre) else nom_ecrit(objet, titre, liens)
    if not s or not o or s == o:
        return
    sorte = ROLES_V2[relation]
    if sorte[0] == "evenement":
        _, verbe, role_sujet, role_objet = sorte
        parties = [(role_sujet, s), (role_objet, o)]
        if role_objet == "agent":
            parties.reverse()
        evenements.append((verbe, parties, False))
        return
    _, role, inverse = sorte
    liens.append((s, role, o))
    if inverse:
        liens.append((o, inverse, s))


regle.sans_references = True   # `vers_takalaya.operations_du_document` ne la passe pas à `ramener_references`


def _inscrire_partout(regle) -> None:
    """Inscrit la règle dans les DEUX copies de `vers_takalaya` quand il est lancé comme script (voir `regles/lieux._inscrire_partout`)."""
    inscrire_regle(regle)
    principal = sys.modules.get("__main__")
    if principal is not None and str(getattr(principal, "__file__", "")).endswith("vers_takalaya.py") and hasattr(principal, "inscrire_regle"):
        principal.inscrire_regle(regle)


_inscrire_partout(regle)
