#!/usr/bin/env python3
"""Le jeu de trajectoires du modèle d'interaction : pour chaque question de 2Wiki, la suite des requêtes à takalaya, leurs résultats
réels, et la phrase de réponse (PLAN-AGENT §3.3 source 1, §6.4 temps 2).

    cd poc && ../.venv/bin/python intellect/interaction_trajectoires.py --jeu data/jeux/2wiki/train.json \\
        --base data/takalaya/2wiki-tout.rkyv --corpus data/corpus/2wiki-tout --sortie data/jeux/interaction/train.jsonl.gz
    cd poc && ../.venv/bin/python intellect/interaction_trajectoires.py --jeu data/jeux/2wiki/dev.json \\
        --base data/takalaya/2wiki-contextes.rkyv --corpus data/corpus/2wiki-contextes --sortie data/jeux/interaction/dev.oracle.jsonl.gz

À quoi ça sert : le modèle d'interaction apprend à demander et à dire en imitant des trajectoires. Une trajectoire est un texte :

    <user> Who is the mother of the director of film Polish-Russian War (Film)? </user>
    <q> resolve Polish-Russian War (Film) </q> <r> #317 Polish-Russian War </r>
    <q> follow #317 director </q> <r> #57 Xawery Żuławski (3) </r>
    <q> follow #57 mother </q> <r> #80 Małgorzata Braunek (2) </r>
    <say> The director of Polish-Russian War is Xawery Żuławski, whose mother is Małgorzata Braunek. </say>

Ce qui vient du jeu : la question, le texte de chaque entité (la suite en casse de titre de la question qui ressemble le plus au sujet de
la première preuve, `depart.decouper_par_la_casse`), et les relations à suivre (la chaîne de preuves de 2Wiki, `evidences`). Ce qui vient
de la base : TOUT le reste — chaque `<r>` est le texte que `requetes.Executeur` rend en exécutant la requête sur la base, ambiguïtés
comprises ; la réponse est la valeur que la base donne, jamais la réponse du jeu.

La politique écrite ici (celle que le modèle imite) :
1. `resolve` du texte de l'entité ; aucun candidat → refus.
2. `follow` de la première relation sur le premier candidat ; aucune valeur → le candidat suivant (la trajectoire garde l'essai vide :
   le modèle apprend à réessayer) ; aucun candidat n'a de valeur → refus.
3. à chaque bond, la valeur la plus comptée ; deux valeurs à égalité de compte en tête → refus (PLAN-INTELLECT §8.5.7, cas 3 : pas de
   tirage) ; aucune valeur → refus (cas 2).
4. deux entités : les deux chaînes, puis `compare` (dates, durées) ou `same` (pays) sur les deux valeurs finales ; « Who lived longer » :
   `follow` de la date de naissance et de la date de mort, `duration`, puis `compare` des deux durées ; `=` → refus.
5. `<say>` : la phrase du gabarit (`interface_questions.phrase_de_reponse`) sur les faits lus — les noms tels que `<r>` les écrit, les
   dates en ISO — ou le refus qui nomme ce qui manque (« … but I don't know who Xawery Żuławski's mother is. »).

L'issue de chaque trajectoire (`issue`), comparée à la réponse du jeu : `juste` (la base donne la bonne réponse), `faux` (la base donne une
autre valeur), `manque` (refus : un fait n'est pas en base), `egalite` (refus : deux valeurs à égalité), `hors_politique` (une forme de
question que la politique ne couvre pas : « Which film has more directors »). Sur le dev, ces issues servent d'étiquettes : un refus est
justifié si la trajectoire de référence finit en `manque` ou `egalite`.
"""

from __future__ import annotations

import os

# OpenBLAS lance 64 fils par processus, qui attendent en tournant (second audit d'optimisation §1.8) : un seul fil de calcul numérique,
# fixé avant le premier import de numpy (ce programme ne fait pas de gros calcul numpy sur le processeur)
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import argparse
import gzip
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from intellect.depart import decouper_par_la_casse  # noqa: E402
from intellect.interface_jeu import cle  # noqa: E402
from intellect.interface_questions import INCONNU, date_iso_de_texte, faits_de_preuves, phrase_de_reponse  # noqa: E402
from intellect.marcheur import chaine_de_la_question, ressemblance_de_noms  # noqa: E402
from intellect.requetes import Executeur, Graphies, Session  # noqa: E402

DEUX_ENTITES = ("comparison", "bridge_comparison")
RELATIONS_DE_DATE = ("date of birth", "date of death", "publication date", "inception")


def sens_de_la_question(question: str) -> str | None:
    """Quel côté d'une comparaison la question demande : « min » (first, earlier, older), « max » (later, younger, more recently, lived
    longer), « same » (same country / nationality), rien sinon (« more directors »). Les mots des entités ne comptent pas : « The Last
    Night Of Scheherazade » ne fait pas de « Which film has the director born first, … » une question en « last »."""
    q = question
    for entite in decouper_par_la_casse(question):
        q = q.replace(entite, " ")
    q = q.lower()
    if re.search(r"same (?:country|nationality|place)|both (?:from|located)", q):
        return "same"
    if re.search(r"more (?:directors|producers)", q):
        return None
    if "lived longer" in q or "younger" in q or re.search(r"\b(?:later|more recently|last)\b", q):
        return "max"
    if "older" in q or re.search(r"\b(?:first|earlier)\b", q):
        return "min"
    return None


def chaines(q: dict) -> list[tuple[str, list[str]]] | None:
    """Les entités de la question et la suite de relations à suivre depuis chacune : [(texte de l'entité tel que la question l'écrit,
    [relations])]. Exemple : « Who is the mother of the director of film Polish-Russian War (Film)? » → [(« Polish-Russian War (Film) »,
    [« director », « mother »])] ; « Which film came out first, Blind Shaft or The Mask Of Fu Manchu? » → [(« Blind Shaft »,
    [« publication date »]), (« The Mask Of Fu Manchu », [« publication date »])]. Rien si les preuves ne se lisent pas ou si une entité
    n'est pas retrouvée dans la question."""
    faits = faits_de_preuves(q)
    if not faits:
        return None
    objets = {cle(o) for _, _, o in faits}
    tetes: list[str] = []
    for s, _, _ in faits:
        if cle(s) not in objets and cle(s) not in [cle(t) for t in tetes]:
            tetes.append(s)
    n = 2 if q["type"] in DEUX_ENTITES else 1
    if len(tetes) < n:
        return None
    tetes = tetes[:n]
    spans = decouper_par_la_casse(q["question"])
    longer = "lived longer" in q["question"].lower()
    if not spans:
        return None
    pris: list[int] = []
    for t in tetes:
        notes = [(ressemblance_de_noms(t, s), -k) for k, s in enumerate(spans) if k not in pris]
        if not notes:
            return None
        meilleure = max(notes)
        if meilleure[0] == 0 and n == 2:
            # une comparaison : les deux entités sont les deux suites de la question, dans l'ordre
            libres = [k for k in range(len(spans)) if k not in pris]
            pris.append(libres[0])
        else:
            pris.append(-meilleure[1])
    entites = []
    for k in pris:
        if longer:
            relations = ["date of birth", "date of death"]
        else:
            # les bonds de la chaîne de preuves depuis l'entité, de proche en proche par la ressemblance des noms (« Philip V » objet,
            # « Philip V of Spain » sujet) : `marcheur.chaine_de_la_question`, celle des démonstrations guidées
            relations = [r for r, _ in chaine_de_la_question(q, spans[k], n == 2)]
        entites.append((spans[k], relations))
    if n == 2:
        # deux entités : la même suite de relations des deux côtés (une comparaison compare deux choses de même nature) ; la plus longue
        # des deux, quand la chaîne de preuves d'un côté est coupée (un second réalisateur listé, un nom qui ne se lit pas de proche en proche)
        longue = max((r for _, r in entites), key=len)
        entites = [(e, longue) for e, _ in entites]
    if any(not r for _, r in entites):
        return None
    if n == 2:
        entites.sort(key=lambda e: q["question"].find(e[0]))   # l'ordre de la question
    return entites


class Trajectoire:
    """Une trajectoire en construction : les requêtes, leurs résultats, les faits lus (pour la phrase et pour le juge de fidélité)."""

    def __init__(self, ex: Executeur, question: str) -> None:
        self.ex = ex
        self.question = question
        self.session = Session()
        self.appels: list[tuple[str, str]] = []
        self.resultats = []
        self.departages: list[dict] = []

    def demander(self, requete: str):
        r = self.ex.executer(requete, self.session)
        self.appels.append((requete, r.texte))
        self.resultats.append(r)
        return r

    def texte(self, say: str) -> str:
        morceaux = [f"<user> {self.question} </user>"]
        for q, r in self.appels:
            morceaux.append(f"<q> {q} </q> <r> {r} </r>")
        morceaux.append(f"<say> {say} </say>")
        return " ".join(morceaux)


def reponse_juste(reponse: str | None, attendu: str) -> bool:
    """La réponse donnée est-elle celle du jeu ? `compose.meme_reponse` (noms normalisés, pays, lieux, personnes, dates), ou tous les
    mots porteurs de la réponse du jeu dans la réponse donnée (« Fukuoka » dans « Fukuoka, Fukuoka Prefecture ») — la même tolérance que
    le juge des phrases (`interface_mesurer.contient_reponse`)."""
    from intellect.compose import meme_reponse
    from intellect.interface_jeu import MOTS_OUTILS
    if not reponse:
        return False
    if re.search(r"\)\s*$", attendu) and reponse_juste(reponse, re.sub(r"\s*\([^)]*\)\s*$", "", attendu)):
        return True                      # « Femme Like U (Donne-Moi Ton Corps) » : la base écrit « Femme Like U »
    if meme_reponse(reponse, attendu):
        return True
    iso = date_iso_de_texte(attendu)
    if iso is not None:
        return reponse == iso or reponse.startswith(iso + "-")     # la base plus précise que le jeu (« 1516-06-12 » pour « 1516 »)
    mots = [m for m in cle(attendu).split() if m not in MOTS_OUTILS]
    donne = f" {cle(reponse)} "
    return bool(mots) and all(f" {m} " in donne for m in mots)


def valeur_de_fait(v) -> str:
    """La valeur d'un fait pour le gabarit : la date en ISO, le nom tel que `<r>` l'écrit."""
    return v.iso if v.iso is not None else v.texte


# ── les égalités (PLAN-AGENT §9.10) ──
# « refus » : le monde A (PLAN-INTELLECT §8.5.7) — deux valeurs au même compte en tête → je ne sais pas.
# « strict » : le monde B décidé par l'utilisateur le 28 octobre 2026 — à égalité, seules restent les valeurs dont la nature lue dans la
#   base (`Executeur.nature`, affichée dans le résultat de `follow`) est celle que la relation attend (`NATURES_ATTENDUES`) ; une seule
#   reste → elle est prise ; sinon refus. « Julian Richards (1) person ; Fangoria (1) » pour un réalisateur → Julian Richards.
# « souple » : la variante mesurée à côté — seules sont retirées les valeurs dont la nature lue est une AUTRE nature ; une valeur sans
#   nature lisible reste (« Julian Richards (1) person ; Fangoria (1) » → les deux restent → refus).
EGALITES = {"mode": "refus"}
EGALITE = object()


def valeur_retenue(t: "Trajectoire", valeurs: list, relation: str):
    """La valeur que la politique prend dans le résultat d'un `follow` : None s'il est vide, `EGALITE` si l'égalité en tête n'est pas
    départagée, la valeur sinon (la plus comptée, ou à égalité celle que la nature désigne, voir `EGALITES`). Un départage est noté dans
    `t.departages`."""
    from intellect.requetes import NATURES_ATTENDUES, VALEURS_MAX
    if not valeurs:
        return None
    if len(valeurs) == 1 or valeurs[0].compte != valeurs[1].compte:
        return valeurs[0]
    mode = EGALITES["mode"]
    attendues = NATURES_ATTENDUES.get(relation)
    egales = [v for v in valeurs if v.compte == valeurs[0].compte]
    if mode == "refus" or not attendues or len(egales) >= VALEURS_MAX:
        return EGALITE                  # cinq valeurs à égalité : d'autres, que `follow` ne montre pas, peuvent l'être aussi
    if mode == "strict":
        restent = [v for v in egales if v.nature in attendues]
    else:
        restent = [v for v in egales if v.nature is None or v.nature in attendues]
    if len(restent) != 1:
        return EGALITE
    t.departages.append({"relation": relation, "egales": [v.rendu() for v in egales], "retenue": restent[0].rendu()})
    return restent[0]


def suivre_chaine(t: Trajectoire, texte: str, relations: list[str]) -> tuple[list[tuple[str, str, str]], object | None, str, str | None]:
    """Exécute la chaîne d'une entité (étapes 1 à 3 de la politique). Rend (faits lus, valeur finale ou None, issue « » / « manque » /
    « egalite », texte affiché de l'entité)."""
    r = t.demander(f"resolve {texte}")
    if not r.valeurs:
        return [], None, "manque", None
    candidats = r.valeurs
    choisi, valeurs = None, []
    for c in candidats:
        rf = t.demander(f"follow {c.repere} {relations[0]}")
        if rf.valeurs:
            choisi, valeurs = c, rf.valeurs
            break
    if choisi is None:
        return [(candidats[0].texte, relations[0], INCONNU)] + [(INCONNU, rel, INCONNU) for rel in relations[1:]], None, "manque", \
            candidats[0].texte
    faits: list[tuple[str, str, str]] = []
    sujet = choisi
    for k, rel in enumerate(relations):
        if k > 0:
            valeurs = t.demander(f"follow {sujet.repere} {rel}").valeurs
        retenue = valeur_retenue(t, valeurs, rel)
        if retenue is None or retenue is EGALITE:
            issue = "manque" if retenue is None else "egalite"
            faits.append((valeur_de_fait(sujet), rel, INCONNU))
            faits += [(INCONNU, r2, INCONNU) for r2 in relations[k + 1:]]
            return faits, None, issue, choisi.texte
        faits.append((valeur_de_fait(sujet), rel, valeur_de_fait(retenue)))
        sujet = retenue
    return faits, sujet, "", choisi.texte


def suivre_duree(t: Trajectoire, texte: str) -> tuple[list[tuple[str, str, str]], object | None, str, str | None]:
    """« Who lived longer » : naissance, mort, `duration`. Rend comme `suivre_chaine`, la valeur finale étant la durée (`$k`)."""
    r = t.demander(f"resolve {texte}")
    if not r.valeurs:
        return [], None, "manque", None
    choisi, naissance = None, []
    for c in r.valeurs:
        rf = t.demander(f"follow {c.repere} date of birth")
        if rf.valeurs:
            choisi, naissance = c, rf.valeurs
            break
    if choisi is None:
        c = r.valeurs[0]
        return [(c.texte, "date of birth", INCONNU), (c.texte, "date of death", INCONNU)], None, "manque", c.texte
    faits = []
    issue = ""
    if len(naissance) > 1 and naissance[0].compte == naissance[1].compte:
        faits.append((choisi.texte, "date of birth", INCONNU))
        issue = "egalite"
    else:
        faits.append((choisi.texte, "date of birth", valeur_de_fait(naissance[0])))
    mort = t.demander(f"follow {choisi.repere} date of death").valeurs
    if not mort or (len(mort) > 1 and mort[0].compte == mort[1].compte):
        faits.append((choisi.texte, "date of death", INCONNU))
        return faits, None, issue or ("manque" if not mort else "egalite"), choisi.texte
    faits.append((choisi.texte, "date of death", valeur_de_fait(mort[0])))
    if issue:
        return faits, None, issue, choisi.texte
    d = t.demander(f"duration {naissance[0].repere} {mort[0].repere}")
    if not d.valeurs:
        return faits, None, "manque", choisi.texte
    return faits, d.valeurs[0], "", choisi.texte


def construire(ex: Executeur, q: dict) -> dict:
    """La trajectoire d'une question (voir le docstring du module) : {question, type, texte, say, reponse, issue, faits, appels, attendu}."""
    from intellect.interface_generative import phrase_gabarit
    question = q["question"]
    sortie = {"question": question, "type": q["type"], "attendu": q["answer"], "_id": q.get("_id")}
    entites = chaines(q)
    sens = sens_de_la_question(question) if q["type"] in DEUX_ENTITES else None
    if not entites or (q["type"] in DEUX_ENTITES and sens is None):
        return {**sortie, "issue": "hors_politique"}
    t = Trajectoire(ex, question)
    tous_faits: list[tuple[str, str, str]] = []
    finales, issues, affiches = [], [], []
    longer = "lived longer" in question.lower()
    for texte, relations in entites:
        faits, finale, issue, affiche = (suivre_duree(t, texte) if longer else suivre_chaine(t, texte, relations))
        tous_faits += faits
        finales.append(finale)
        issues.append(issue)
        affiches.append(affiche)
    reponse = None
    issue = next((i for i in issues if i), "")
    if not issue and len(finales) == 2:
        a, b = finales
        if sens == "same":
            d = t.demander(f"same {a.repere} {b.repere}")
            reponse = d.decision or None
        else:
            d = t.demander(f"compare {a.repere} {b.repere}")
            if d.decision in ("<", ">"):
                premier = (d.decision == "<") == (sens == "min")
                reponse = affiches[0] if premier else affiches[1]
            elif d.decision == "=":
                issue = "egalite"
            else:
                issue = "manque"
    elif not issue:
        reponse = valeur_de_fait(finales[0])
    if issue:
        reponse = None
    if not tous_faits:
        say = phrase_gabarit(question, [], None)
    else:
        say = phrase_de_reponse(question, reponse, tous_faits, q["type"])
    if issue:
        issue_finale = issue
    else:
        issue_finale = "juste" if reponse_juste(reponse, q["answer"]) else "faux"
    return {**sortie, "texte": t.texte(say), "say": say, "reponse": reponse, "issue": issue_finale, "faits": tous_faits,
            "appels": t.appels, "entites": [e for e, _ in entites], "relations": [r for _, r in entites],
            "departages": t.departages}


# ── les dialogues à deux tours (PLAN-AGENT §6.4 temps 2) : « Who directed X? » puis « And where was the director born? » ──
# le premier tour demande la première relation d'une question composée ; le second, la deuxième, sur la personne du premier tour, sans la
# nommer : le modèle doit reprendre le nœud lu au premier tour (son id est dans le contexte), pas re-résoudre
PREMIER_TOUR = {"director": ("Who directed {E}?", "the director"), "performer": ("Who performed {E}?", "the performer"),
                "composer": ("Who composed {E}?", "the composer"), "founded by": ("Who founded {E}?", "the founder"),
                "father": ("Who is the father of {E}?", "the father"), "mother": ("Who is the mother of {E}?", "the mother"),
                "spouse": ("Who is the spouse of {E}?", "the spouse"), "child": ("Who is the child of {E}?", "the child"),
                "producer": ("Who produced {E}?", "the producer")}
SECOND_TOUR = {"place of birth": "And where was {R} born?", "place of death": "And where did {R} die?",
               "date of birth": "And when was {R} born?", "date of death": "And when did {R} die?",
               "country of citizenship": "And what nationality is {R}?", "educated at": "And where did {R} study?",
               "award received": "And which award did {R} receive?", "place of burial": "And where was {R} buried?",
               "employer": "And where did {R} work?", "cause of death": "And what did {R} die of?",
               "father": "And who is the father of {R}?", "mother": "And who is the mother of {R}?",
               "spouse": "And who is the spouse of {R}?", "child": "And who is the child of {R}?",
               "sibling": "And who is the sibling of {R}?"}


def dialogue(ex: Executeur, q: dict) -> dict | None:
    """Un dialogue à deux tours fabriqué depuis une question composée de 2Wiki à deux relations (r1, r2) dont la base a la chaîne : tour 1
    « Who directed Polish-Russian War (Film)? » (resolve, follow r1, la phrase) ; tour 2 « And who is the mother of the director? » (follow
    r2 sur le nœud du tour 1, la phrase). Rend {tours: [{question, attendu}, …], texte (les deux tours à la suite), issue (celle du tour 2)}
    ou rien si la question n'a pas cette forme."""
    from intellect.interface_generative import phrase_gabarit
    if q["type"] != "compositional":
        return None
    entites = chaines(q)
    if not entites or len(entites[0][1]) != 2:
        return None
    texte, (r1, r2) = entites[0]
    if r1 not in PREMIER_TOUR or r2 not in SECOND_TOUR:
        return None
    gabarit1, role = PREMIER_TOUR[r1]
    q1 = gabarit1.format(E=texte)
    q2 = SECOND_TOUR[r2].format(R=role)
    t = Trajectoire(ex, q1)
    faits1, finale1, issue1, _ = suivre_chaine(t, texte, [r1])
    attendu1 = (chaine_de_la_question(q, texte, False) or [(None, None)])[0][1]
    if issue1 or finale1 is None:
        return None                     # le second tour n'a de sens que si le premier a une réponse
    say1 = phrase_de_reponse(q1, valeur_de_fait(finale1), faits1, q["type"])
    texte1 = t.texte(say1)
    t.question = q2
    debut = len(t.appels)
    valeurs = t.demander(f"follow {finale1.repere} {r2}").valeurs
    retenue = valeur_retenue(t, valeurs, r2)
    if retenue is None or retenue is EGALITE:
        issue = "manque" if retenue is None else "egalite"
        faits2 = [(valeur_de_fait(finale1), r2, INCONNU)]
        reponse = None
    else:
        faits2 = [(valeur_de_fait(finale1), r2, valeur_de_fait(retenue))]
        reponse = valeur_de_fait(retenue)
        issue = "juste" if reponse_juste(reponse, q["answer"]) else "faux"
    say2 = phrase_de_reponse(q2, reponse, faits2, q["type"]) if faits2 else phrase_gabarit(q2, [], None)
    tour2 = [f"<user> {q2} </user>"] + [f"<q> {x} </q> <r> {y} </r>" for x, y in t.appels[debut:]] + [f"<say> {say2} </say>"]
    return {"question": q["question"], "type": "dialogue", "tours": [{"question": q1, "attendu": attendu1, "say": say1},
                                                                    {"question": q2, "attendu": q["answer"], "say": say2}],
            "texte": texte1 + " " + " ".join(tour2), "issue": issue, "appels": t.appels, "relations": [r1, r2], "entite": texte,
            "departages": t.departages}


_TRAVAIL: dict = {}


def _initialiser(chemin_base: str, chemin_graphies: str, chemin_titres: str | None, egalites: str = "refus") -> None:
    import takalaya
    base = takalaya.Archive.open(chemin_base)
    titres = Path(chemin_titres).read_text(encoding="utf-8").splitlines() if chemin_titres else []
    EGALITES["mode"] = egalites
    _TRAVAIL["ex"] = Executeur(base, Graphies.depuis_fichier(Path(chemin_graphies)), titres=titres, natures=egalites != "refus")


def _construire(q: dict) -> dict:
    try:
        if _TRAVAIL.get("dialogues"):
            return dialogue(_TRAVAIL["ex"], q) or {"question": q["question"], "type": q["type"], "attendu": q["answer"],
                                                   "issue": "hors_politique"}
        return construire(_TRAVAIL["ex"], q)
    except Exception as erreur:              # une question qui casse ne doit pas arrêter les 167 000 autres : elle est comptée
        return {"question": q["question"], "type": q["type"], "attendu": q["answer"], "issue": "erreur", "erreur": repr(erreur)}


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--jeu", type=Path, required=True)
    p.add_argument("--base", type=Path, required=True)
    p.add_argument("--corpus", type=Path, required=True, help="data/corpus/<nom> sans extension (titres et graphies)")
    p.add_argument("--sortie", type=Path, required=True)
    p.add_argument("--exclure", type=Path, nargs="*", default=[], help="des jeux dont les questions sont tenues à l'écart (le dev)")
    p.add_argument("--processus", type=int, default=16)
    p.add_argument("--limite", type=int, default=None)
    p.add_argument("--dialogues", action="store_true", help="les dialogues à deux tours (questions composées) au lieu des trajectoires")
    p.add_argument("--egalites", choices=["refus", "strict", "souple"], default="strict",
                   help="refus : monde A ; strict (défaut, monde B décidé le 28 octobre 2026) / souple : départage par la nature, §9.10")
    args = p.parse_args(argv)
    _TRAVAIL["dialogues"] = args.dialogues
    t0 = time.time()
    questions = json.load(open(args.jeu, encoding="utf-8"))
    if args.limite:
        questions = questions[: args.limite]
    exclues = set()
    for chemin in args.exclure:
        exclues |= {q["question"] for q in json.load(open(chemin, encoding="utf-8"))}
    avant = len(questions)
    questions = [q for q in questions if q["question"] not in exclues]
    print(f"{len(questions):,} questions ({avant - len(questions):,} tenues à l'écart)", flush=True)
    graphies = args.base.with_suffix(".graphies.json")
    if not graphies.exists():
        import takalaya
        from intellect.requetes import construire_graphies
        construire_graphies(takalaya.Archive.open(str(args.base)), args.corpus, graphies)
    import multiprocessing as mp
    args.sortie.parent.mkdir(parents=True, exist_ok=True)
    issues: Counter = Counter()
    departages: Counter = Counter()      # les trajectoires où une égalité a été départagée par la nature, par issue
    par_type: dict[str, Counter] = {}
    ctx = mp.get_context("fork")
    with ctx.Pool(args.processus, initializer=_initialiser, initargs=(str(args.base), str(graphies), f"{args.corpus}.titres.txt", args.egalites)) as pool, \
            gzip.open(args.sortie, "wt", encoding="utf-8") as f:
        for n, tr in enumerate(pool.imap(_construire, questions, chunksize=32)):
            issues[tr["issue"]] += 1
            if tr.get("departages"):
                departages[tr["issue"]] += 1
            par_type.setdefault(tr["type"], Counter())[tr["issue"]] += 1
            f.write(json.dumps(tr, ensure_ascii=False) + "\n")
            if (n + 1) % 10000 == 0:
                print(f"  {n + 1:,} · {time.time() - t0:.0f} s · {dict(issues)}", flush=True)
    resume = {"questions": len(questions), "egalites": args.egalites, "issues": dict(issues),
              "departagees": dict(departages), "par_type": {k: dict(v) for k, v in par_type.items()},
              "duree_s": round(time.time() - t0), "base": str(args.base), "jeu": str(args.jeu)}
    Path(str(args.sortie).replace(".jsonl.gz", ".resume.json")).write_text(json.dumps(resume, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(resume, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
