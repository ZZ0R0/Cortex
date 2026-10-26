"""La cause de la mort dans l'ingestion : `die{agent: P, cause: C}` quand la phrase dit de quoi P est mort sans que l'extracteur relie les
deux (PLAN-INTELLECT §8.11).

À quoi ça sert : « cause of death » a 39 « non écrit » sur 78 faits du banc (26 octobre 2026). L'extracteur écrit `die{cause: X}` pour
« Cooper died of a heart attack » (`vers_takalaya`, correction `cause_mort`), mais seulement quand le verbe a son sujet et que la cause
pend directement à lui. Les phrases manquées : « He was deported to France and jailed, dying of pneumonia in 1803 » (`die` sans sujet,
subordonné à `deport`), « She died after a short illness » (« after » donne un moment), « Victoria died after suffering a stroke », « Duarte
died … due to complications from a stroke », « until her death by starvation » (le nom « death », pas le verbe).

Ce que la règle écrit : `die{agent: P, cause: C}`, la forme que lisent le banc et les lecteurs. P est le sujet du verbe par remontée
(`lieux._sujet`), un nom propre (un pronom ramené au titre l'est), ou le possesseur du nom « death » ; le titre de l'article est préféré
quand la phrase le nomme en partie.

Les formes reconnues :
1. **« died of C »** : C un nom commun (pas un lieu, une date, l'âge, un lieu commun : « died of old age » n'est pas écrit) ou un nom
   propre de maladie (« Parkinson's disease ») ; **« died from C »** : C une maladie (`MALADIES`) ;
2. **« died after / following C »**, **« died after suffering C »**, **« died due to (complications from) C »** : C une maladie
   (`MALADIES`) ;
3. **« his/her death by / from / of C »** ;
4. **« was executed by firing squad »** : le peloton est la cause (`MOYENS_D_EXECUTION`).
Témoin : `CORTEX_SANS_CORRECTION=cause_deces`.
"""

from __future__ import annotations

import os
import sys

from cortex.comptage import correction_active
from cortex.extraction import Mot
from ingestion.dates import VERBES_MORT, est_date
from ingestion.regles.lieux import _Contexte, _dependants, _est_lieu, _objets, _sujet
from ingestion.regles.parente import _titre_est_une_oeuvre
from ingestion.vers_takalaya import inscrire_regle

Evenement = tuple[str, list[tuple[str, str]], bool]

MALADIES = frozenset({
    "illness", "disease", "stroke", "cancer", "pneumonia", "tuberculosis", "attack", "failure", "infection", "fever", "complication",
    "leukemia", "leukaemia", "emphysema", "cirrhosis", "sclerosis", "diabetes", "edema", "oedema", "aneurysm", "hemorrhage", "haemorrhage",
    "embolism", "thrombosis", "sepsis", "malaria", "cholera", "typhus", "typhoid", "smallpox", "plague", "influenza", "flu", "dysentery",
    "asthma", "bronchitis", "dementia", "tumor", "tumour", "lymphoma", "overdose", "wound", "injury", "poisoning", "suicide",
    "drowning", "starvation", "euthanasia", "consumption", "apoplexy", "seizure", "arrest", "disorder", "syndrome", "ailment", "sickness",
    "alzheimer", "parkinson", "melanoma", "carcinoma", "hepatitis", "aids", "hiv", "covid-19", "measles", "meningitis", "peritonitis",
    "gangrene", "uremia", "apoplexy", "exhaustion", "dehydration", "hypothermia", "asphyxiation", "suffocation", "burn", "gunshot",
})
# « died from a hospital bed », « died of old age » : pas une maladie mais pas une cause fausse non plus — « age » reste écarté (le compte
# est fait ailleurs : `vers_takalaya.lieu_plausible` en fait une circonstance)
NON_CAUSES = frozenset({"age", "home", "hospital", "bed", "house", "residence", "time", "day", "night", "year", "month", "week", "way",
                        "office", "result", "part", "end", "side", "consequence", "complication", "cause", "reason"})
MOTS_DE_SUITE = frozenset({"complication", "complications", "consequence", "consequences", "effect", "effects", "result", "results"})
QUALIFICATIFS_DE_LA_CAUSE = frozenset({"short", "long", "brief", "sudden", "lengthy", "prolonged", "severe", "undisclosed", "mysterious",
                                       "unspecified", "unknown", "unexpected", "protracted", "painful"})
MOYENS_D_EXECUTION = frozenset({"squad", "guillotine", "hanging", "beheading", "stoning", "crucifixion", "injection", "electrocution"})
VERBES_DE_SOUFFRANCE = frozenset({"suffer", "contract", "develop", "battle"})


def _est_maladie(m: Mot) -> bool:
    """« heart attack » oui (« attack ») ; « parkinson's disease » oui ; « pneumonia » oui ; « paris » non."""
    return any(w.rstrip("'s") in MALADIES or w in MALADIES for w in m.base.replace("'s", "").split(" "))


def _est_cause(m: Mot) -> bool:
    """Le complément de « died of / from » qui est une cause : une maladie, ou un nom commun qui n'est ni un lieu, ni une date, ni un mot
    de `NON_CAUSES`."""
    if est_date(m.base) or m.base.split(" ")[-1] in NON_CAUSES:
        return False
    if _est_maladie(m):
        return True
    return m.categorie == "NOUN" and not _est_lieu(m)


def _cause_de(mots: list[Mot], o: int, maladie_seule: bool) -> list[int]:
    """La cause que désigne le complément `o` : « suffering a stroke » → stroke ; « complications from a stroke » → stroke ; une maladie ;
    sinon, si `maladie_seule` est faux, tout nom qui est une cause (`_est_cause`)."""
    m = mots[o]
    if m.categorie == "VERB":
        return [d for d in _dependants(mots, o, frozenset({"dobj"})) if _est_maladie(mots[d])] if m.base in VERBES_DE_SOUFFRANCE else []
    if m.base.split(" ")[-1] in MOTS_DE_SUITE:
        # « complications from a stroke », « the consequences of an abscess » : la cause est dessous ; seule, « complication » ne dit rien
        return [c for q in _dependants(mots, o, frozenset({"prep"})) if mots[q].base in ("of", "from") for c in _objets(mots, q)
                if _est_maladie(mots[c])]
    return [o] if _est_maladie(m) or (not maladie_seule and _est_cause(m)) else []


def _causes_par(mots: list[Mot], tete: int, prepositions: frozenset[str], maladie_seule: bool) -> list[int]:
    """Les causes introduites par une des prépositions sous `tete` (et par « due to ») : « died of pneumonia », « died after suffering a
    stroke », « died … due to complications from a stroke »."""
    sortie: list[int] = []
    for p in _dependants(mots, tete, frozenset({"prep", "agent"})):
        if p < tete:
            continue                                      # « … and of an illegitimate son named Baldwin (died 973) » : un « of » avant le verbe
        if mots[p].base in prepositions:
            for o in _objets(mots, p) + [c for c in _dependants(mots, p, frozenset({"pcomp"})) if mots[c].categorie == "VERB"]:
                sortie += _cause_de(mots, o, maladie_seule)
        elif mots[p].base == "due":                       # « died … due to complications from a stroke » : « due » préposition
            for o in _objets(mots, p):
                sortie += _cause_de(mots, o, True)
        elif "of" in prepositions:
            # « died in 1999 of pneumonia », « died in 1957 in France of cancer » : le « of » pend à la date ou au lieu
            for o in _objets(mots, p):
                for q in _dependants(mots, o, frozenset({"prep"})):
                    if mots[q].base == "of":
                        sortie += [c for c in _objets(mots, q) if _est_maladie(mots[c])]
    for d in _dependants(mots, tete):
        if mots[d].base == "due":
            for p in _dependants(mots, d, frozenset({"prep"})):
                if mots[p].base == "to":
                    for o in _objets(mots, p):
                        sortie += _cause_de(mots, o, True)
    return list(dict.fromkeys(sortie))


def nom_de_la_cause(mots: list[Mot], c: int) -> str:
    """La cause écrite avec les mots que l'analyse a laissés devant elle : « from renal failure » → « renal failure » (« renal », adjectif,
    est un mot à part), « of lung failure » → « lung failure » ; les qualificatifs de durée sont retirés ensuite (`QUALIFICATIFS_DE_LA_CAUSE`) ;
    une maladie en « -itis » garde sa forme écrite (le lemme de « meningitis » est « meningiti ») ; l'âge collé en bout est retiré."""
    devant = sorted(d for d in _dependants(mots, c, frozenset({"amod", "compound"})) if d < c and mots[d].categorie in ("ADJ", "NOUN", "PROPN"))
    pris: list[int] = []
    attendu = c - 1
    for d in reversed(devant):
        if d != attendu:
            break
        pris.insert(0, d)
        attendu = d - 1
    tete = mots[c].forme.lower() if mots[c].forme.lower().endswith(("itis", "osis", "sis", "emia", "aemia")) else mots[c].base
    morceaux = " ".join([mots[d].base for d in pris] + [tete]).split(" ")
    while len(morceaux) > 1 and morceaux[-1] in ("age", "aged"):
        morceaux.pop()                                    # « from a heart attack aged 54 » : la fusion colle l'âge à la cause
    return " ".join(morceaux)


def regle(mots: list[Mot], titre: str | None) -> tuple[list[Evenement], list[tuple[str, str, str]]]:
    """Les événements `die{agent: P, cause: C}` d'un document (voir la docstring du module).

    Exemple : « He was deported to France and jailed, dying of pneumonia in 1803. » (titre « Toussaint Louverture ») →
    [("die", [("agent", "toussaint louverture"), ("cause", "pneumonia")], False)].
    """
    if not correction_active("cause_deces"):
        return [], []
    ctx = _Contexte(mots, titre)
    evenements: list[Evenement] = []
    vus: set[tuple[str, str]] = set()
    oeuvre = _titre_est_une_oeuvre(mots, titre)

    def emettre(s: int | None, c: int) -> None:
        if s is None or mots[s].categorie != "PROPN":
            return
        porteurs = ctx.porteurs(s)
        if not porteurs:
            return
        p = ctx.titre if ctx.titre and ctx.titre in porteurs else porteurs[0]
        if p == ctx.titre and oeuvre:
            return                                        # « Beauty and the Beast (1946 film) » : « he died of grief » parle du personnage
        cause = nom_de_la_cause(mots, c)
        mots_cause = cause.split(" ")
        if len(mots_cause) > 1 and mots_cause[0] in QUALIFICATIFS_DE_LA_CAUSE:
            cause = " ".join(mots_cause[1:])              # « a short illness » → illness : la graphie de la cause, pas sa durée
        if p == cause or len(cause) < 3 or (p, cause) in vus:
            return
        vus.add((p, cause))
        evenements.append(("die", [("agent", p), ("cause", cause)], False))

    for k, m in enumerate(mots):
        if m.categorie == "VERB" and m.base in VERBES_MORT:
            # « died of X » : tout nom qui est une cause ; « died from X » : une maladie seulement (« born in Beijing … died from the Manchu
            # Plain Yellow Banner Fuca clan » : « from » dit d'où elle venait)
            causes = (_causes_par(mots, k, frozenset({"of"}), False) + _causes_par(mots, k, frozenset({"from"}), True)
                      + _causes_par(mots, k, frozenset({"after", "following"}), True))
            if causes:
                s = _sujet(mots, k)
                for c in causes:
                    emettre(s, c)
        elif m.categorie == "NOUN" and m.base == "death":
            possesseurs = [p for p in _dependants(mots, k, frozenset({"poss"})) if mots[p].categorie == "PROPN"]
            if possesseurs:
                for c in _causes_par(mots, k, frozenset({"by", "from", "of"}), True):
                    emettre(possesseurs[0], c)
        elif m.categorie == "VERB" and m.base == "execute":
            s = _sujet(mots, k)
            for p in _dependants(mots, k, frozenset({"agent", "prep"})):
                if mots[p].base == "by":
                    for o in _objets(mots, p):
                        if mots[o].base.split(" ")[-1] in MOYENS_D_EXECUTION:
                            emettre(s, o)
    return evenements, []


inscrire_regle(regle)

# Même palliatif que `parente.py` : lancé par son chemin, `vers_takalaya.py` vit sous le nom `__main__` avec sa propre liste de règles.
_script = sys.modules.get("__main__")
if _script is not None and hasattr(_script, "inscrire_regle") and getattr(_script, "__file__", "").endswith("vers_takalaya.py"):
    _script.inscrire_regle(regle)
