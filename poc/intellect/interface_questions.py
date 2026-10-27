#!/usr/bin/env python3
"""Les réponses aux questions de l'interface générative : les gabarits par relation, la réponse en phrase et le refus, et le jeu
« question + chaîne → réponse » fabriqué depuis le train de 2Wiki (PLAN-INTELLECT §8.6, §8.5.7).

    .venv/bin/python poc/intellect/interface_questions.py --sortie poc/data/jeux/interface/questions-train.jsonl.gz

À quoi ça sert : le répondeur (`compose.py`, le marcheur) rend une chaîne de faits — pour « Who is the mother of the director of film
Polish-Russian War? » : (Polish-Russian War, director, Xawery Żuławski), (Xawery Żuławski, mother, Małgorzata Braunek) — et la réponse
(Małgorzata Braunek). L'interface doit en faire UNE phrase qui répond à la question et ne dit que la chaîne : « The director of
Polish-Russian War is Xawery Żuławski, whose mother is Małgorzata Braunek. ». Le jeu V2 n'a pas de telles phrases (il a des phrases de
Wikipédia, pas des réponses) : on les écrit par gabarit depuis les preuves du train de 2Wiki (`evidences` : la chaîne vraie de chaque
question), et le modèle apprend ces gabarits en même temps que les phrases du jeu V2. Le même gabarit est **le repli** de l'interface :
quand aucune phrase du faisceau ne passe la relecture, c'est la phrase du gabarit qui sort.

Les gabarits (`RELATIONS`) : pour chaque relation, quatre formes — la proposition (« {S} was born in {O} »), la relative qui s'accroche
à l'objet du fait précédent (« who was born in {O} »), le groupe nominal (« the director of {S} ») et la question indirecte (« where {S}
was born », pour le refus). Une relation absente de la table prend la forme générale (« The {relation} of {S} is {O} »).

**« Je ne sais pas »** (§8.5.7) : un fait inconnu s'écrit avec l'objet « ? » (et le sujet « ? » pour les sauts suivants) ; la phrase dit
ce qui est connu, puis « but I don't know … » avec la question indirecte du premier fait inconnu ; rien de connu : « I don't know who the
mother of the director of Polish-Russian War is. ». Jamais « il n'en a pas » : la base ne sait pas qu'un fait est faux.

Le jeu (`paires_2wiki`) : chaque question du train de 2Wiki donne une paire (entrée : la question, la réponse, la chaîne de preuves ;
sortie : la phrase du gabarit) ; une sur cinq est tronquée au hasard (un saut et les suivants deviennent « ? ») et sa sortie est le refus.
Aucune question du dev ni du test de 2Wiki n'y entre.
"""

from __future__ import annotations

import argparse
import gzip
import json
import random
import re
import sys
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from intellect.interface_jeu import cle, entree_des_faits, nom_du_sujet  # noqa: E402

INCONNU = "?"
MOIS_ANGLAIS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")


def est_date_iso(valeur: str) -> bool:
    """« 1516-06-12 », « 1980-06 », « 2003 » (et « -0044 ») sont des dates ISO tronquées ; « Paris » non."""
    return bool(re.fullmatch(r"-?\d{3,4}(-\d{2}(-\d{2})?)?", valeur or ""))


def date_en_anglais(valeur: str) -> str:
    """Une date ISO tronquée écrite en anglais : « 1516-06-12 » → « 12 June 1516 », « 1980-06 » → « June 1980 », « 2003 » → « 2003 »."""
    morceaux = valeur.lstrip("-").split("-")
    annee = str(int(morceaux[0])) + (" BC" if valeur.startswith("-") else "")
    if len(morceaux) == 3 and int(morceaux[1]) and int(morceaux[2]):
        return f"{int(morceaux[2])} {MOIS_ANGLAIS[int(morceaux[1]) - 1]} {annee}"
    if len(morceaux) >= 2 and int(morceaux[1]):
        return f"{MOIS_ANGLAIS[int(morceaux[1]) - 1]} {annee}"
    return annee


def date_avec_preposition(valeur: str) -> str:
    """« on 12 June 1516 », « in June 1980 », « in 2003 »."""
    texte = date_en_anglais(valeur)
    return ("on " if texte[:1].isdigit() and " " in texte else "in ") + texte


def date_iso_de_texte(texte: str) -> str | None:
    """Une date écrite (« 12 June 1516 », « November 7, 1959 », « 2003 ») en ISO tronquée (« 1516-06-12 », « 1959-11-07 », « 2003 »)."""
    from ingestion.dates import analyser_date_texte
    base = analyser_date_texte(texte or "")
    if not base:
        return None
    annee, mois, jour = (int(x) for x in base[2:].split("-"))
    return f"{annee:04d}" + (f"-{mois:02d}" if mois else "") + (f"-{jour:02d}" if jour else "")


# ── les gabarits par relation : proposition, relative, groupe nominal, question indirecte ──
# {S} le sujet (un nom, ou un groupe nominal « the director of X »), {O} l'objet ; {D} l'objet daté avec sa préposition (« on 12 June 1516 »)
RELATIONS: dict[str, dict[str, str]] = {
    "director": {"prop": "The director of {S} is {O}", "rel": "which was directed by {O}", "gn": "the director of {S}",
                 "qi": "who directed {S}"},
    "composer": {"prop": "The composer of {S} is {O}", "rel": "whose composer is {O}", "gn": "the composer of {S}",
                 "qi": "who the composer of {S} is"},
    "performer": {"prop": "The performer of {S} is {O}", "rel": "which is performed by {O}", "gn": "the performer of {S}",
                  "qi": "who performed {S}"},
    "creator": {"prop": "The creator of {S} is {O}", "rel": "which was created by {O}", "gn": "the creator of {S}",
                "qi": "who created {S}"},
    "producer": {"prop": "The producer of {S} is {O}", "rel": "which was produced by {O}", "gn": "the producer of {S}",
                 "qi": "who produced {S}"},
    "founded by": {"prop": "{S} was founded by {O}", "rel": "which was founded by {O}", "gn": "the founder of {S}",
                   "qi": "who founded {S}"},
    "father": {"prop": "{S'} father is {O}", "rel": "whose father is {O}", "gn": "{S'} father", "qi": "who {S'} father is"},
    "mother": {"prop": "{S'} mother is {O}", "rel": "whose mother is {O}", "gn": "{S'} mother", "qi": "who {S'} mother is"},
    "spouse": {"prop": "{S'} spouse is {O}", "rel": "whose spouse is {O}", "gn": "{S'} spouse", "qi": "who {S'} spouse is"},
    "child": {"prop": "{S'} child is {O}", "rel": "whose child is {O}", "gn": "{S'} child", "qi": "who {S'} child is"},
    "sibling": {"prop": "{S'} sibling is {O}", "rel": "whose sibling is {O}", "gn": "{S'} sibling", "qi": "who {S'} sibling is"},
    "date of birth": {"prop": "{S} was born {D}", "rel": "who was born {D}", "gn": "the date of birth of {S}", "qi": "when {S} was born"},
    "date of death": {"prop": "{S} died {D}", "rel": "who died {D}", "gn": "the date of death of {S}", "qi": "when {S} died"},
    "place of birth": {"prop": "{S} was born in {O}", "rel": "who was born in {O}", "gn": "the place of birth of {S}",
                       "qi": "where {S} was born"},
    "place of death": {"prop": "{S} died in {O}", "rel": "who died in {O}", "gn": "the place of death of {S}", "qi": "where {S} died"},
    "place of burial": {"prop": "{S} is buried in {O}", "rel": "who is buried in {O}", "gn": "the place of burial of {S}",
                        "qi": "where {S} is buried"},
    "cause of death": {"prop": "The cause of death of {S} is {O}", "rel": "whose cause of death is {O}",
                       "gn": "the cause of death of {S}", "qi": "what the cause of death of {S} is"},
    "country of citizenship": {"prop": "{S} is a citizen of {O}", "rel": "who is a citizen of {O}", "gn": "the country of {S}",
                               "qi": "which country {S} is a citizen of"},
    "country": {"prop": "{S} is in {O}", "rel": "which is in {O}", "gn": "the country of {S}", "qi": "which country {S} is in"},
    "country of origin": {"prop": "{S} is from {O}", "rel": "which is from {O}", "gn": "the country of origin of {S}",
                          "qi": "which country {S} is from"},
    "publication date": {"prop": "{S} was released {D}", "rel": "which was released {D}", "gn": "the release date of {S}",
                         "qi": "when {S} was released"},
    "inception": {"prop": "{S} was founded {D}", "rel": "which was founded {D}", "gn": "the founding date of {S}",
                  "qi": "when {S} was founded"},
    "educated at": {"prop": "{S} was educated at {O}", "rel": "who was educated at {O}", "gn": "the school of {S}",
                    "qi": "where {S} was educated"},
    "employer": {"prop": "{S} worked for {O}", "rel": "who worked for {O}", "gn": "the employer of {S}", "qi": "who {S} worked for"},
    "award received": {"prop": "{S} received the award {O}", "rel": "who received the award {O}", "gn": "the award of {S}",
                       "qi": "which award {S} received"},
    "occupation": {"prop": "{S} is {a} {O}", "rel": "who is {a} {O}", "gn": "the occupation of {S}", "qi": "what {S'} occupation is"},
    # les relations les plus fréquentes du jeu V2 (le repli d'une liste de faits sans question)
    "instance of": {"prop": "{S} is {a} {O}", "rel": "which is {a} {O}", "gn": "the type of {S}", "qi": "what {S} is"},
    "subclass of": {"prop": "{S} is a kind of {O}", "rel": "which is a kind of {O}", "gn": "the class of {S}", "qi": "what {S} is"},
    "heritage designation": {"prop": "{S} is {a} {O}", "rel": "which is {a} {O}", "gn": "the designation of {S}",
                             "qi": "what the designation of {S} is"},
    "located in the administrative territorial entity": {"prop": "{S} is located in {O}", "rel": "which is located in {O}",
                                                         "gn": "the location of {S}", "qi": "where {S} is located"},
    "location": {"prop": "{S} is located in {O}", "rel": "which is located in {O}", "gn": "the location of {S}",
                 "qi": "where {S} is located"},
    "headquarters location": {"prop": "{S} is based in {O}", "rel": "which is based in {O}", "gn": "the headquarters of {S}",
                              "qi": "where {S} is based"},
    "contains the administrative territorial entity": {"prop": "{S} contains {O}", "rel": "which contains {O}",
                                                       "gn": "a part of {S}", "qi": "what {S} contains"},
    "shares border with": {"prop": "{S} borders {O}", "rel": "which borders {O}", "gn": "a neighbour of {S}",
                           "qi": "what {S} borders"},
    "member of sports team": {"prop": "{S} played for {O}", "rel": "who played for {O}", "gn": "the team of {S}",
                              "qi": "which team {S} played for"},
    "member of political party": {"prop": "{S} is a member of {O}", "rel": "who is a member of {O}", "gn": "the party of {S}",
                                  "qi": "which party {S} is a member of"},
    "member of": {"prop": "{S} is a member of {O}", "rel": "which is a member of {O}", "gn": "a group of {S}",
                  "qi": "what {S} is a member of"},
    "position held": {"prop": "{S} held the position of {O}", "rel": "who held the position of {O}", "gn": "the position of {S}",
                      "qi": "which position {S} held"},
    "participant in": {"prop": "{S} took part in {O}", "rel": "who took part in {O}", "gn": "an event of {S}",
                       "qi": "what {S} took part in"},
    "cast member": {"prop": "{S} stars {O}", "rel": "which stars {O}", "gn": "a cast member of {S}", "qi": "who stars in {S}"},
    "author": {"prop": "{S} was written by {O}", "rel": "which was written by {O}", "gn": "the author of {S}", "qi": "who wrote {S}"},
    "screenwriter": {"prop": "{S} was written by {O}", "rel": "which was written by {O}", "gn": "the screenwriter of {S}",
                     "qi": "who wrote {S}"},
    "record label": {"prop": "{S} was released by {O}", "rel": "which was released by {O}", "gn": "the label of {S}",
                     "qi": "which label released {S}"},
    "named after": {"prop": "{S} is named after {O}", "rel": "which is named after {O}", "gn": "the namesake of {S}",
                    "qi": "what {S} is named after"},
    "part of": {"prop": "{S} is part of {O}", "rel": "which is part of {O}", "gn": "the whole of {S}", "qi": "what {S} is part of"},
    "has part(s)": {"prop": "{S} includes {O}", "rel": "which includes {O}", "gn": "a part of {S}", "qi": "what {S} includes"},
    "point in time": {"prop": "{S} took place {D}", "rel": "which took place {D}", "gn": "the date of {S}", "qi": "when {S} took place"},
    "start time": {"prop": "{S} started {D}", "rel": "which started {D}", "gn": "the start of {S}", "qi": "when {S} started"},
    "date of official opening": {"prop": "{S} opened {D}", "rel": "which opened {D}", "gn": "the opening date of {S}",
                                 "qi": "when {S} opened"},
    "population": {"prop": "{S} has a population of {O}", "rel": "which has a population of {O}", "gn": "the population of {S}",
                   "qi": "what the population of {S} is"},
    "capital": {"prop": "The capital of {S} is {O}", "rel": "whose capital is {O}", "gn": "the capital of {S}",
                "qi": "what the capital of {S} is"},
    "follows": {"prop": "{S} follows {O}", "rel": "which follows {O}", "gn": "the predecessor of {S}", "qi": "what {S} follows"},
    "country for sport": {"prop": "{S} competes for {O}", "rel": "who competes for {O}", "gn": "the sporting country of {S}",
                          "qi": "which country {S} competes for"},
}


def article(mot: str) -> str:
    """« a » ou « an » devant un mot : « an impact crater », « a university », « an hour »."""
    bas = (mot or "").lower()
    voyelle = bas[:1] in "aeiou" and not bas.startswith(("uni", "use", "usu", "eu", "one", "ur")) or bas.startswith(("hour", "honest", "heir"))
    return "an" if voyelle else "a"
# la nationalité écrite par un gentilé (« American ») : « {S} is American » au lieu de « is a citizen of American »
GENTILE = {"country of citizenship": {"prop": "{S} is {O}", "rel": "who is {O}"},
           "country of origin": {"prop": "{S} is {O}", "rel": "which is {O}"},
           "country": {"prop": "{S} is {O}", "rel": "which is {O}"}}


PAYS_AVEC_ARTICLE = frozenset({"United States", "United Kingdom", "Netherlands", "Philippines", "Czech Republic", "Soviet Union",
                               "United States of America", "Dominican Republic", "Central African Republic", "Bahamas",
                               "United Arab Emirates", "Republic of Ireland", "People's Republic of China", "Maldives", "Gambia"})


def possessif(sujet: str) -> str:
    """« Xawery Żuławski » → « Xawery Żuławski's » ; « James » → « James' » ; un groupe nominal (« the director of X ») → « the … of the
    director of X » n'est pas possible au possessif : rend « the {nom} of » à placer devant (voir `gabarit`)."""
    return sujet + ("'" if sujet.endswith("s") else "'s")


_GENTILES_CONNUS: set[str] | None = None
_PAYS_CONNUS: set[str] = set()       # les libellés des lieux qui ont un gentilé : « new zealand » est un pays avant d'être un gentilé


def est_gentile(objet: str) -> bool:
    """« American », « French » (un gentilé de la table Wikidata) ; « France » non."""
    global _GENTILES_CONNUS
    if _GENTILES_CONNUS is None:
        try:
            from intellect.interface_jeu import charger_gentiles
            table = charger_gentiles()
            _GENTILES_CONNUS = {g for v in table.values() for g in v}
            _PAYS_CONNUS.update(table)
        except Exception:  # pragma: no cover - la base Wikidata absente
            _GENTILES_CONNUS = set()
    return cle(objet) in _GENTILES_CONNUS and cle(objet) not in _PAYS_CONNUS


def gabarit(relation: str, forme: str, sujet: str, objet: str = "") -> str:
    """Une forme (« prop », « rel », « gn », « qi ») d'une relation, remplie. Le possessif d'un groupe nominal devient « the mother of the
    director of X ». Exemple : (« mother », « prop », « Xawery Żuławski », « Małgorzata Braunek ») → « Xawery Żuławski's mother is
    Małgorzata Braunek »."""
    table = RELATIONS.get(relation)
    if table is None and re.match(r"^(\w+ed|located|part|known|made|owned|born|built|run)\b", relation):
        # une relation au participe (« located on astronomical body », « followed by », « replaced by ») : « {S} is {relation} {O} »
        table = {"prop": "{S} is {relation} {O}", "rel": "which is {relation} {O}", "gn": "what {S} is {relation}",
                 "qi": "what {S} is {relation}"}
    if table is None and relation.endswith(" of"):
        # (v2) une relation qui finit par « of » (« capital of », « facet of ») : (Magnolia, capital of, Columbia County) → « Magnolia is
        # the capital of Columbia County » (le gabarit général écrivait « The capital of of Magnolia is Columbia County », à l'envers)
        table = {"prop": "{S} is the {relation} {O}", "rel": "which is the {relation} {O}", "gn": "what {S} is the {relation}",
                 "qi": "what {S} is the {relation}"}
    table = table or {"prop": "The {relation} of {S} is {O}", "rel": "whose {relation} is {O}", "gn": "the {relation} of {S}",
                      "qi": "what the {relation} of {S} is"}
    if forme in ("prop", "rel") and relation in GENTILE and est_gentile(objet):
        table = {**table, **GENTILE[relation]}
    texte = table[forme]
    if "{S'}" in texte:
        nom_relation = relation
        if sujet.lower().startswith("the ") or sujet == INCONNU:
            texte = texte.replace("{S'} " + nom_relation, "the " + nom_relation + " of {S}")
        else:
            texte = texte.replace("{S'}", possessif(sujet))
    d = date_avec_preposition(objet) if est_date_iso(objet) else objet
    if objet in PAYS_AVEC_ARTICLE and ("in {O}" in texte or "of {O}" in texte or "from {O}" in texte):
        objet = "the " + objet
    texte = texte.replace("{a}", article(objet))
    texte = texte.replace("{S}", sujet).replace("{O}", date_en_anglais(objet) if est_date_iso(objet) else objet) \
        .replace("{D}", d).replace("{relation}", relation)
    return texte[:1].upper() + texte[1:] if forme == "prop" else texte


def _phrase(texte: str) -> str:
    texte = " ".join(texte.split())
    return texte[:1].upper() + texte[1:] + ("" if texte.endswith((".", "?", "!")) else ".")


def _predicat(relation: str, sujet: str, objet: str) -> str | None:
    """Le prédicat seul d'un fait, pour joindre deux faits du même sujet (« was born in 1935 and died in 1991 ») : la relative sans
    « who » / « which » ; rien quand la relative ne s'y prête pas (« whose father is … »)."""
    rel = gabarit(relation, "rel", sujet, objet)
    m = re.match(r"^(?:who|which) (.+)$", rel)
    return m.group(1) if m else None


def rendre_chaine(faits: list[tuple[str, str, str]]) -> str:
    """Des faits connus en propositions : un fait dont le sujet est l'objet du fait précédent s'accroche en relative (« …, whose mother
    is A ») ; un fait du même sujet que le précédent s'ajoute par « and » (« was born in 1935 and died in 1991 ») ; les autres font une
    proposition nouvelle, jointe par « and » (deux) ou « ; » (plus). Exemple : [(Polish-Russian War, director, Xawery Żuławski), (Xawery
    Żuławski, mother, Małgorzata Braunek)] → « The director of Polish-Russian War is Xawery Żuławski, whose mother is Małgorzata
    Braunek »."""
    propositions: list[str] = []
    debuts_gabarit: list[bool] = []
    precedent = None
    for s, r, o in faits:
        predicat = _predicat(r, s, o)
        if precedent is not None and cle(s) == cle(precedent[2]) and propositions:
            propositions[-1] += ", " + gabarit(r, "rel", s, o)
        elif precedent is not None and cle(s) == cle(precedent[0]) and propositions and predicat \
                and _predicat(precedent[1], *precedent[0::2]) and ", " not in propositions[-1]:
            propositions[-1] += " and " + predicat
        else:
            propositions.append(gabarit(r, "prop", s, o))
            debuts_gabarit.append((RELATIONS.get(r) or {"prop": "The "})["prop"].startswith("The "))
        precedent = (s, r, o)
    # « The director of … » en tête d'une proposition qui n'est pas la première : « the director of … » ; pas un nom propre (« The Mask
    # of Fu Manchu »)
    propositions = [p if k == 0 or not debuts_gabarit[k] else p[:1].lower() + p[1:] for k, p in enumerate(propositions)]
    if len(propositions) == 2:
        return f"{propositions[0]}, and {propositions[1]}" if (", " in propositions[0] or " and " in propositions[0]) \
            else f"{propositions[0]} and {propositions[1]}"
    return "; ".join(propositions)


def question_indirecte(relations: list[str], sujet: str) -> str:
    """La question indirecte d'une suite de relations depuis un sujet : (« director », « mother ») depuis « Polish-Russian War » → « who
    the mother of the director of Polish-Russian War is »."""
    gn = sujet
    for r in relations[:-1]:
        gn = gabarit(r, "gn", gn)
    return gabarit(relations[-1], "qi", gn)


def refus(faits: list[tuple[str, str, str]], relation_derivee: str | None = None, sujet_question: str | None = None) -> str:
    """La phrase de refus : ce qui est connu, puis « but I don't know » et la question indirecte de ce qui manque. Exemple :
    [(Polish-Russian War, director, Xawery Żuławski), (Xawery Żuławski, mother, ?)] → « The director of Polish-Russian War is Xawery
    Żuławski, but I don't know who Xawery Żuławski's mother is. » ; tout inconnu → « I don't know who the mother of the director of
    Polish-Russian War is. »."""
    connus = [f for f in faits if f[0] != INCONNU and f[2] != INCONNU]
    manquants = [f for f in faits if f not in connus]
    if not manquants:
        return _phrase(rendre_chaine(connus))
    # les manquants qui se suivent depuis un même sujet connu (« ? » au sujet : l'objet du saut précédent, inconnu)
    morceaux = []
    k = 0
    while k < len(manquants):
        s, r, _ = manquants[k]
        suite = [r]
        while k + 1 < len(manquants) and manquants[k + 1][0] == INCONNU:
            k += 1
            suite.append(manquants[k][1])
        if s == INCONNU:
            s = sujet_question or s
        if relation_derivee and not connus and len(manquants) == len(faits):
            morceaux.append(f"who {possessif(s)} {relation_derivee} is")
        else:
            morceaux.append(question_indirecte(suite, s))
        k += 1
    inconnu = " or ".join(morceaux)
    if not connus:
        return _phrase(f"I don't know {inconnu}")
    return _phrase(f"{rendre_chaine(connus)}, but I don't know {inconnu}")


DEBUTS_DE_PREDICAT = ("is ", "was ", "came ", "has ", "had ", "died ", "lived ", "were ", "did ", "does ", "released ", "born ")


def decision(question: str, reponse: str, noms: list[str]) -> str | None:
    """La proposition qui répond à une comparaison : « Which film came out first, Blind Shaft or The Mask Of Fu Manchu? » et « The Mask of
    Fu Manchu » → « The Mask of Fu Manchu came out first » ; « Yes » / « No » pour une question fermée ; rien si la tournure n'est pas
    reconnue (la phrase dit alors « The answer is X »)."""
    if cle(reponse) in ("yes", "no"):
        return reponse.capitalize()
    q = question.strip()
    positions = [q.lower().find(n.lower()) for n in noms if n and q.lower().find(n.lower()) > 0]
    fin = min(positions) if positions else -1
    if fin <= 0:
        m = re.search(r",\s*[^,]+ or [^,]+\?$", q)
        fin = m.start() if m else -1
    if fin <= 0:
        return None
    avant = re.sub(r"(,|\s+out of|\s+between|:)\s*$", "", q[:fin].strip()).strip()
    m = re.match(r"^(?:Who|Which(?:\s+(?:film|movie|one|person|song|album|band|country|place))?)\s+(.*)$", avant)
    if not m or not m.group(1).startswith(DEBUTS_DE_PREDICAT):
        return None
    return f"{reponse} {m.group(1)}"


def bouts_de_chaine(faits: list[tuple[str, str, str]]) -> list[tuple[str, str | None]]:
    """Pour chaque tête de chaîne (un sujet qui n'est l'objet d'aucun fait), la valeur au bout de sa chaîne : [(A, director, M), (M, date of
    birth, 1905), (B, director, N), (N, date of birth, 1926)] → [(A, 1905), (B, 1926)] ; « ? » ou une chaîne coupée → (A, None)."""
    objets = {cle(o) for _, _, o in faits}
    tetes = []
    for s, _, _ in faits:
        if s != INCONNU and cle(s) not in objets and cle(s) not in [cle(t) for t in tetes]:
            tetes.append(s)
    return [(t, v) for t, v, _ in _bouts(faits, tetes)]


def _bouts(faits, tetes) -> list[tuple[str, str | None, str | None]]:
    """(tête, valeur au bout, relation du dernier saut) pour chaque tête."""
    sortie = []
    for t in tetes:
        courant, valeur, relation, vus = t, None, None, set()
        while True:
            suivant = next((f for f in faits if cle(f[0]) == cle(courant) and f not in vus), None)
            if suivant is None:
                break
            vus.add(suivant)
            valeur, relation = suivant[2], suivant[1]
            if valeur == INCONNU:
                valeur = None
                break
            courant = valeur
        sortie.append((t, valeur, relation))
    return sortie


RELATIONS_DE_PAYS_DE_QUESTION = frozenset({"country", "country of citizenship", "country of origin"})


def _date_comparable(a: str, b: str) -> int | None:
    """-1 si la date a est avant b, 1 si après, None si on ne peut pas trancher (égales, ou même année et l'une sans mois)."""
    if not (est_date_iso(a) and est_date_iso(b)):
        return None
    ta = [int(x) * (-1 if a.startswith("-") and k == 0 else 1) for k, x in enumerate(a.lstrip("-").split("-"))]
    tb = [int(x) * (-1 if b.startswith("-") and k == 0 else 1) for k, x in enumerate(b.lstrip("-").split("-"))]
    for k in range(min(len(ta), len(tb))):
        if ta[k] != tb[k]:
            return -1 if ta[k] < tb[k] else 1
    return None


def conclusion_des_faits(question: str | None, faits: list[tuple[str, str, str]]) -> str | None:
    """La conclusion qu'une question de comparaison tire des faits donnés, sans rien savoir d'autre : « yes » / « no » pour « … the same
    country / nationality? » (les deux valeurs au bout des chaînes sont-elles le même pays, gentilés et alias compris) ; la tête de chaîne
    choisie pour « … first / earlier / older » (la date la plus ancienne) et « … later / more recently / younger » (la plus récente).
    Rien pour une autre question, une chaîne incomplète, deux dates qu'on ne peut pas départager (« lived longer », « more directors » :
    rien). Exemple : (« Are director of film Ladies' Man and director of film The Darling Of The Rich both from the same country? »,
    [(Ladies' Man, director, Lothar Mendes), (Lothar Mendes, country of citizenship, Germany), (The Darling of the Rich, director, John G.
    Adolfi), (John G. Adolfi, country of citizenship, United States)]) → « no »."""
    if not question or not faits:
        return None
    faits = [tuple(f) for f in faits]
    q = question.lower()
    bouts = bouts_de_chaine(faits)
    if len(bouts) != 2 or any(v is None for _, v in bouts):
        return None
    (a, va), (b, vb) = bouts
    if re.search(r"same (?:country|nationality)", q):
        # les deux chaînes doivent finir sur un pays (« Stuart Sender » au bout d'un saut director, « district » au bout d'un rôle de
        # takalaya ne se comparent pas)
        tetes = [x for x, _ in bouts]
        derniers = [r for _, _, r in _bouts(faits, tetes)]
        if any(r not in RELATIONS_DE_PAYS_DE_QUESTION for r in derniers) or est_date_iso(va) or est_date_iso(vb):
            return None
        from intellect.compose import meme_pays
        return "yes" if meme_pays(va, vb) else "no"
    if re.search(r"lived longer|more (?:directors|producers)|scope", q):
        return None
    if "younger" in q:
        sens = "max"
    elif "older" in q:
        sens = "min"
    elif re.search(r"\b(?:later|more recently)\b", q):
        sens = "max"
    elif re.search(r"\b(?:first|earlier)\b", q):
        sens = "min"
    else:
        return None
    ordre = _date_comparable(va, vb)
    if ordre is None:
        return None
    return a if (ordre < 0) == (sens == "min") else b


RELATION_DERIVEE = re.compile(r"\b((?:paternal|maternal) grand(?:father|mother)|(?:father|mother|son|daughter|child|sibling|brother|sister)-in-law"
                              r"|uncle|aunt|step(?:father|mother|parent)|grand(?:child|son|daughter|father|mother)|nephew|niece|cousin)\b")


def relation_derivee(question: str) -> str | None:
    """La relation dérivée qu'une question d'inférence demande : « Who is X's paternal grandfather? » → « paternal grandfather » ; « Who
    is the father-in-law of X? » → « father-in-law » ; « Who is the mother of the director of film X? » → rien (deux relations simples)."""
    m = RELATION_DERIVEE.search(question)
    return m.group(1) if m else None


def phrase_de_reponse(question: str, reponse: str | None, faits: list[tuple[str, str, str]], type_question: str | None = None) -> str:
    """La phrase de réponse par gabarit (le repli de l'interface, et la sortie du jeu de questions). Une chaîne complète : la chaîne,
    précédée de la décision pour une comparaison (« Yes: … », « The Mask of Fu Manchu came out first: … ») et de la relation dérivée pour
    une inférence (« X's paternal grandfather is A: … ») ; un fait inconnu : `refus`.
    Exemple : (« Who is the mother of the director of film Polish-Russian War? », « Małgorzata Braunek », la chaîne) → « The director of
    Polish-Russian War is Xawery Żuławski, whose mother is Małgorzata Braunek. »."""
    derivee = relation_derivee(question)
    sujet_question = faits[0][0] if faits else None
    if any(INCONNU in (s, o) for s, _, o in faits) or not reponse:
        return refus(faits, derivee, sujet_question)
    chaine = rendre_chaine(faits)
    sujets = []
    for s, _, _ in faits:
        if cle(s) not in [cle(x) for x in sujets] and s != INCONNU:
            sujets.append(s)
    objets = {cle(o) for _, _, o in faits}
    tetes = [s for s in sujets if cle(s) not in objets]
    if type_question in ("comparison", "bridge_comparison") or cle(reponse) in ("yes", "no") or \
            conclusion_des_faits(question, faits) is not None:
        reponse = next((s for s in tetes if cle(s) == cle(reponse)), reponse)     # la graphie des faits, pas celle de la question
        d = decision(question, reponse, tetes)
        return _phrase(f"{d}: {chaine}" if d else f"The answer is {reponse}: {chaine}")
    if derivee and faits:
        rendu = date_en_anglais(reponse) if est_date_iso(reponse) else reponse
        return _phrase(f"{possessif(faits[0][0])} {derivee} is {rendu}: {chaine}")
    return _phrase(chaine)


def entree_de_question(question: str, reponse: str | None, faits: list[tuple[str, str, str]]) -> str:
    """L'entrée du modèle pour une question : « <q> question <a> réponse <m> nom <f> … » (sans « <a> » quand la réponse est inconnue)."""
    texte = entree_des_faits(faits, "nom", question)
    if reponse:
        texte = texte.replace(" <m> ", f" <a> {reponse} <m> ", 1)
    return texte


def faits_de_preuves(q: dict) -> list[tuple[str, str, str]] | None:
    """La chaîne d'une question du train de 2Wiki, dans l'ordre où la réponse se construit : les noms sans parenthèse finale, les dates en
    ISO tronquée. Une question de comparaison « bridge » (4 preuves : deux films, leurs deux réalisateurs) est remise en deux chaînes
    (film A → réalisateur → date, film B → …). Rend rien si une date ne se lit pas."""
    faits = []
    for s, r, o in q["evidences"]:
        if r in ("date of birth", "date of death", "publication date", "inception"):
            iso = date_iso_de_texte(o)
            if iso is None:
                return None
            o = iso
        faits.append((nom_du_sujet(s), r, nom_du_sujet(o) if not est_date_iso(o) else o))
    # l'ordre de la chaîne : chaque fait dont le sujet est l'objet d'un fait déjà placé vient juste après lui
    ordonnes: list[tuple[str, str, str]] = []
    restants = list(faits)
    while restants:
        f = restants.pop(0)
        ordonnes.append(f)
        suites = [g for g in restants if cle(g[0]) == cle(f[2]) or cle(g[0]).startswith(cle(f[2]) + " ")]
        for g in suites:
            restants.remove(g)
            ordonnes.append((f[2], g[1], g[2]))
    return ordonnes


def tronquer(faits: list[tuple[str, str, str]], hasard: random.Random) -> list[tuple[str, str, str]]:
    """Un fait de la chaîne (et les sauts qui en partent) rendu inconnu, pour apprendre le refus. Exemple : [(E, director, M), (M, mother,
    A)] → [(E, director, M), (M, mother, ?)] ou [(E, director, ?), (?, mother, ?)]."""
    k = hasard.randrange(len(faits))
    sortie = list(faits)
    perdu = faits[k][2]
    sortie[k] = (faits[k][0], faits[k][1], INCONNU)
    for i in range(k + 1, len(faits)):
        if cle(faits[i][0]) == cle(perdu):
            sortie[i] = (INCONNU, faits[i][1], INCONNU)
            perdu = faits[i][2]
    return sortie


def paires_2wiki(chemin: Path, part_refus: float = 0.2, graine: int = 0):
    """Les paires « question + chaîne → phrase » du train de 2Wiki (voir le docstring du module) ; rend des dict {entree, sortie, faits,
    question, type, refus}."""
    hasard = random.Random(graine)
    for q in json.load(open(chemin, encoding="utf-8")):
        faits = faits_de_preuves(q)
        if not faits:
            continue
        reponse = q["answer"]
        if est_date_iso(date_iso_de_texte(reponse) or "") and not any(cle(reponse) == cle(o) for _, _, o in faits):
            reponse = date_iso_de_texte(reponse)
        est_refus = hasard.random() < part_refus
        if est_refus:
            faits = tronquer(faits, hasard)
            reponse = None
        sortie = phrase_de_reponse(q["question"], reponse, faits, q["type"])
        yield {"entree": entree_de_question(q["question"], reponse, faits), "sortie": sortie, "faits": faits,
               "question": q["question"], "type": q["type"], "refus": est_refus}


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--jeu", type=Path, default=RACINE_POC / "data" / "jeux" / "2wiki" / "train.json")
    p.add_argument("--sortie", type=Path, default=RACINE_POC / "data" / "jeux" / "interface" / "questions-train.jsonl.gz")
    p.add_argument("--montrer", type=int, default=0)
    args = p.parse_args(argv)
    n = refus_n = 0
    with gzip.open(args.sortie, "wt", encoding="utf-8") as f:
        for paire in paires_2wiki(args.jeu):
            f.write(json.dumps(paire, ensure_ascii=False) + "\n")
            n += 1
            refus_n += paire["refus"]
            if n <= args.montrer:
                print(paire["entree"], "\n  →", paire["sortie"])
    print(f"{n:,} paires (dont {refus_n:,} refus) → {args.sortie}")


if __name__ == "__main__":
    main()
