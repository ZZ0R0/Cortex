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

    def __init__(self, ex: Executeur, question: str, session: Session | None = None) -> None:
        self.ex = ex
        self.question = question
        self.session = session or Session()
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


def construire(ex: Executeur, q: dict, session: Session | None = None) -> dict:
    """La trajectoire d'une question (voir le docstring du module) : {question, type, texte, say, reponse, issue, faits, appels, attendu}."""
    from intellect.interface_generative import phrase_gabarit
    question = q["question"]
    sortie = {"question": question, "type": q["type"], "attendu": q["answer"], "_id": q.get("_id")}
    entites = chaines(q)
    sens = sens_de_la_question(question) if q["type"] in DEUX_ENTITES else None
    if not entites or (q["type"] in DEUX_ENTITES and sens is None):
        return {**sortie, "issue": "hors_politique"}
    t = Trajectoire(ex, question, session)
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


# ═══════════ plan 2 : la conversation rangée dans takalaya (PLAN-REFLEXION §12 ; `intellect/conversation.py`) ═══════════
# La fenêtre du modèle ne garde que le tour en cours : `<user> … </user>` et ce que le modèle écrit et lit pendant ce tour. Ce que les tours
# précédents ont établi est dans le calque de la conversation : les résultats de `follow`, `compare`, `same`, `duration` y sont écrits
# comme faits par l'exécuteur, ce que l'utilisateur affirme y est écrit par `note`. Le modèle le relit par `recall`.
#
# Un dialogue à deux tours, au plan 2 (réel, dev, base canonique) :
#     tour 1 : <user> Who directed Polish-Russian War (Film)? </user> <q> resolve Polish-Russian War (Film) </q>
#              <r> #367 [2wiki] Polish-Russian War </r> <q> follow #367 director </q> <r> #108 [2wiki] Xawery Żuławski (3) person </r>
#              <say> The director of Polish-Russian War is Xawery Żuławski. </say>
#     tour 2 : <user> And who is the mother of the director? </user> <q> recall director </q>
#              <r> @1 [conversation › tour 1 · follow] #367 [2wiki] Polish-Russian War · director · #108 [2wiki] Xawery Żuławski </r>
#              <q> follow #108 mother </q> <r> #… [2wiki] Małgorzata Braunek (2) person </r> <say> … </say>
# Le tour 2 est une suite d'entraînement à lui seul : le tour 1 n'y est pas.

RAPPEL_DE_LA_RELATION = {r: r for r in PREMIER_TOUR}          # « the director » → `recall director` (le nom de la relation lue au tour 1)

PERSONNELS = [  # (clé, affirmation, correction, question finale, réponse)
    ("my sister", "My sister is called {V}.", "Actually, my sister is called {V}.", "What is my sister called?", "Your sister is called {V}"),
    ("my brother", "My brother is called {V}.", "Actually, my brother is called {V}.", "What is my brother called?", "Your brother is called {V}"),
    ("my cat", "My cat is called {V}.", "Actually, my cat is called {V}.", "What is my cat called?", "Your cat is called {V}"),
    ("my dog", "My dog is called {V}.", "Actually, my dog is called {V}.", "What is my dog called?", "Your dog is called {V}"),
    ("my neighbour", "My neighbour is called {V}.", "Actually, my neighbour is called {V}.", "What is my neighbour called?",
     "Your neighbour is called {V}"),
    ("my best friend", "My best friend is called {V}.", "Actually, my best friend is called {V}.", "What is my best friend called?",
     "Your best friend is called {V}"),
    ("my teacher", "My teacher is called {V}.", "Actually, my teacher is called {V}.", "What is my teacher called?",
     "Your teacher is called {V}"),
    ("my cousin", "My cousin is called {V}.", "Actually, my cousin is called {V}.", "What is my cousin called?", "Your cousin is called {V}"),
]
PRENOMS = ("Paule Paulette Mistigri Anouk Bastien Camille Dorian Elise Fanny Gaspard Hugo Ines Jules Katell Lena Maelle Nils Oscar "
           "Pauline Quentin Romane Sacha Tiphaine Ugo Victoire Wassim Yanis Zoe Amandine Benoit Clementine Damien Eloise Florent "
           "Gwenaelle Honorine Isaure Joachim Kilian Leopold Mathis Noemie Ombeline Perrine Raphael Solene Timothee Ursule Valentin "
           "Yvonne Albane Barnabe Capucine Diane Emeric Faustine Gautier Heloise Ignace Josephine Lancelot Melusine Nestor Octave "
           "Philippine Roxane Severin Tristan Violette Aurore Baptiste Celestin Delphine Eugenie Firmin Guillemette Hortense Irene "
           "Jeanne Leontine Marius Ninon Olympe Prosper Rosalie Sidonie Theophile Valere").split()
FILM = ("my favourite film", "My favourite film is {V}.", "Who directed my favourite film?")


def fermer_le_tour(question: str, appels: list[tuple[str, str]], say: str) -> str:
    """Le texte d'un tour : `<user> … </user>`, ses requêtes et résultats, `<say> … </say>` (la fenêtre du modèle à ce tour)."""
    return " ".join([f"<user> {question} </user>"] + [f"<q> {q} </q> <r> {r} </r>" for q, r in appels] + [f"<say> {say} </say>"])


def tour_affirmation(ex: Executeur, s: Session, cle_: str, valeur: str, phrase: str, reponse: str) -> dict:
    """Un tour où l'utilisateur affirme : `note clé = valeur` ; la phrase redit le fait."""
    t = Trajectoire(ex, phrase, s)
    t.demander(f"note {cle_} = {valeur}")
    say = f"Noted: {reponse[0].lower() + reponse[1:]}."
    return {"question": phrase, "sorte": "affirmation", "texte": fermer_le_tour(phrase, t.appels, say), "say": say, "appels": t.appels,
            "issue": "juste", "attendu": valeur}


def tour_rappel_personnel(ex: Executeur, s: Session, cle_: str, question: str, reponse: str, attendu: str, tour_attendu: int) -> dict:
    """La question finale sur un fait personnel : `recall clé` ; la réponse est le fait le plus récent, avec le tour où il a été dit."""
    t = Trajectoire(ex, question, s)
    r = t.demander(f"recall {cle_}")
    faits = r.arguments[1] if len(r.arguments) > 1 else []
    if not faits:
        say = f"I don't know: you have not told me about {cle_.replace('my ', 'your ', 1)}."
        valeur, tour_lu = None, None
    else:
        valeur, tour_lu = faits[0].parties.get("valeur"), faits[0].tour
        say = f"{reponse.format(V=valeur)} (you told me at turn {tour_lu})."
    return {"question": question, "sorte": "final", "texte": fermer_le_tour(question, t.appels, say), "say": say, "appels": t.appels,
            "reponse": valeur, "attendu": attendu, "issue": "juste" if valeur == attendu else "faux",
            "provenance": {"tour": tour_lu, "exécuteur": "user"}, "provenance_attendue": {"tour": tour_attendu, "exécuteur": "user"}}


def tour_rappel_film(ex: Executeur, s: Session, question: str, film: str, attendu: str | None, tour_attendu: int) -> dict:
    """« Who directed my favourite film? » : `recall my favourite film`, `resolve` du film relu, `follow director`."""
    t = Trajectoire(ex, question, s)
    r = t.demander(f"recall {FILM[0]}")
    faits = r.arguments[1] if len(r.arguments) > 1 else []
    if not faits:
        say = "I don't know: you have not told me about your favourite film."
        return {"question": question, "sorte": "final", "texte": fermer_le_tour(question, t.appels, say), "say": say,
                "appels": t.appels, "reponse": None, "attendu": attendu, "issue": "manque",
                "provenance": {"tour": None}, "provenance_attendue": {"tour": tour_attendu, "exécuteur": "user"}}
    lu, tour_lu = faits[0].parties.get("valeur"), faits[0].tour
    faits_lus, finale, issue, _ = suivre_chaine(t, lu, ["director"])
    reponse = valeur_de_fait(finale) if finale is not None and not issue else None
    debut = f"Your favourite film is {lu} (you told me at turn {tour_lu})."
    say = f"{debut} {phrase_de_reponse(f'Who directed {lu}?', reponse, faits_lus, 'compositional')}" if faits_lus else \
        f"{debut} I don't know who directed it."
    issue_finale = issue or ("juste" if reponse_juste(reponse, attendu or "") else "faux")
    return {"question": question, "sorte": "final", "texte": fermer_le_tour(question, t.appels, say), "say": say, "appels": t.appels,
            "reponse": reponse, "attendu": attendu, "issue": issue_finale, "film": lu,
            "provenance": {"tour": tour_lu, "exécuteur": "user"}, "provenance_attendue": {"tour": tour_attendu, "exécuteur": "user"}}


def dialogue_dans_le_calque(ex: Executeur, q: dict, s: Session) -> list[dict] | None:
    """Les deux tours d'un dialogue (voir `dialogue`) dans une conversation rangée dans takalaya : le second tour relit le premier par
    `recall <relation>` au lieu de l'avoir dans sa fenêtre. Rend les deux tours, ou rien si la question n'a pas la forme (ou si le premier
    tour n'a pas de réponse en base). Ouvre deux tours dans la conversation de `s`."""
    if q["type"] != "compositional":
        return None
    entites = chaines(q)
    if not entites or len(entites[0][1]) != 2:
        return None
    texte, (r1, r2) = entites[0]
    if r1 not in PREMIER_TOUR or r2 not in SECOND_TOUR:
        return None
    gabarit1, role = PREMIER_TOUR[r1]
    q1, q2 = gabarit1.format(E=texte), SECOND_TOUR[r2].format(R=role)
    debut = s.conversation.tour if s.conversation is not None else 0
    s.nouveau_tour()
    t1 = Trajectoire(ex, q1, s)
    faits1, finale1, issue1, _ = suivre_chaine(t1, texte, [r1])
    if issue1 or finale1 is None:
        s.conversation.rembobiner(debut)
        return None
    attendu1 = (chaine_de_la_question(q, texte, False) or [(None, None)])[0][1]
    say1 = phrase_de_reponse(q1, valeur_de_fait(finale1), faits1, q["type"])
    tour1 = {"question": q1, "sorte": "dialogue1", "texte": fermer_le_tour(q1, t1.appels, say1), "say": say1, "appels": t1.appels,
             "attendu": attendu1, "issue": "juste" if reponse_juste(valeur_de_fait(finale1), attendu1 or "") else "faux",
             "reponse": valeur_de_fait(finale1)}
    s.nouveau_tour()
    t2 = Trajectoire(ex, q2, s)
    rappel = t2.demander(f"recall {RAPPEL_DE_LA_RELATION[r1]}")
    if not rappel.valeurs:
        faits2, reponse, issue = [(INCONNU, r2, INCONNU)], None, "manque"
    else:
        sujet = rappel.valeurs[0]
        valeurs = t2.demander(f"follow {sujet.repere} {r2}").valeurs
        retenue = valeur_retenue(t2, valeurs, r2)
        if retenue is None or retenue is EGALITE:
            issue = "manque" if retenue is None else "egalite"
            faits2, reponse = [(valeur_de_fait(sujet), r2, INCONNU)], None
        else:
            faits2, reponse = [(valeur_de_fait(sujet), r2, valeur_de_fait(retenue))], valeur_de_fait(retenue)
            issue = "juste" if reponse_juste(reponse, q["answer"]) else "faux"
    say2 = phrase_de_reponse(q2, reponse, faits2, q["type"])
    tour2 = {"question": q2, "sorte": "dialogue2", "texte": fermer_le_tour(q2, t2.appels, say2), "say": say2, "appels": t2.appels,
             "attendu": q["answer"], "issue": issue, "reponse": reponse, "relu_au_tour": s.conversation.tour - 1}
    return [tour1, tour2]


def dialogue_plan2(ex: Executeur, q: dict) -> dict | None:
    """Un dialogue à deux tours du plan 2, dans sa propre conversation (jetée à la fin)."""
    from intellect.conversation import Memoire
    mem = _TRAVAIL.get("memoire_") or _TRAVAIL.setdefault("memoire_", Memoire())
    conv = mem.ouvrir()
    try:
        tours = dialogue_dans_le_calque(ex, q, Session(conversation=conv))
    finally:
        conv.fermer()
    if tours is None:
        return None
    return {"question": q["question"], "type": "dialogue", "tours": tours, "textes": [x["texte"] for x in tours],
            "texte": " ".join(x["texte"] for x in tours), "issue": tours[1]["issue"], "appels": tours[0]["appels"] + tours[1]["appels"],
            "departages": []}


def conversation_longue(ex: Executeur, numero: int, simples: list[dict], composees: list[dict], films: list[tuple[str, str]],
                        tours_max: int = 20) -> dict:
    """Une conversation de `tours_max` tours (plan 2, test de fin (b)) : au tour 1 un fait que l'utilisateur affirme (« My sister is called
    Paule. », ou « My favourite film is X. ») ; aux tours 2 à `tours_max - 1` des questions de 2Wiki, trois dialogues à deux tours, une
    autre affirmation (un autre nom), et pour un fait personnel une correction (« Actually, my sister is called Paulette. ») dans la moitié
    des conversations ; au dernier tour la question sur le fait du tour 1 (« What is my sister called? », « Who directed my favourite
    film? »). Tout est tiré par `random.Random(numero)` dans les listes données : le même numéro rend la même conversation.

    Rend {type: conversation, numero, tours: [{tour, sorte, question, texte, say, issue, attendu, …}], textes (les tours à apprendre :
    affirmations, corrections, dialogues, final ; une question simple est déjà une trajectoire du jeu)}."""
    import random as _random
    from intellect.conversation import Memoire
    hasard = _random.Random(numero)
    mem = _TRAVAIL.get("memoire_") or _TRAVAIL.setdefault("memoire_", Memoire())
    conv = mem.ouvrir()
    s = Session(conversation=conv)
    tours: list[dict] = []
    try:
        personnel = hasard.random() < 0.5
        cles = hasard.sample(PERSONNELS, 2)
        prenoms = hasard.sample(PRENOMS, 3)
        if personnel:
            cle_, affirme, corrige, finale, reponse = cles[0]
            premier = (cle_, prenoms[0], affirme.format(V=prenoms[0]), reponse.format(V=prenoms[0]))
        else:
            film, attendu_film = films[hasard.randrange(len(films))]
            premier = (FILM[0], film, FILM[1].format(V=film), f"Your favourite film is {film}")
        s.nouveau_tour()
        tours.append(tour_affirmation(ex, s, *premier))
        # le plan des tours 2 … tours_max - 1
        milieu = ["simple"] * (tours_max - 2)
        places = list(range(len(milieu) - 1))
        hasard.shuffle(places)
        pris: set[int] = set()
        for _ in range(3):                              # trois dialogues, chacun sur deux tours qui se suivent
            for p in places:
                if p not in pris and p + 1 not in pris and p + 1 < len(milieu):
                    milieu[p], milieu[p + 1] = "dialogue", "dialogue_suite"
                    pris |= {p, p + 1}
                    break
        libres = [k for k in range(len(milieu)) if k not in pris]
        hasard.shuffle(libres)
        milieu[libres[0]] = "autre_affirmation"
        if personnel and hasard.random() < 0.5:
            milieu[libres[1]] = "correction"
        tour_attendu, attendu = 1, premier[1]
        for sorte in milieu:
            if sorte == "dialogue_suite":
                continue
            if sorte == "dialogue":
                paire = None
                for _ in range(20):
                    paire = dialogue_dans_le_calque(ex, composees[hasard.randrange(len(composees))], s)
                    if paire:
                        break
                if paire:
                    tours += paire
                    continue
                sorte = "simple"                        # aucun dialogue trouvé en 20 tirages : deux questions simples à la place
            s.nouveau_tour()
            if sorte == "autre_affirmation":
                cle2, affirme2, _, _, reponse2 = cles[1]
                tours.append(tour_affirmation(ex, s, cle2, prenoms[2], affirme2.format(V=prenoms[2]), reponse2.format(V=prenoms[2])))
            elif sorte == "correction":
                cle_, _, corrige, _, reponse = cles[0]
                tours.append({**tour_affirmation(ex, s, cle_, prenoms[1], corrige.format(V=prenoms[1]), reponse.format(V=prenoms[1])),
                              "sorte": "correction"})
                tour_attendu, attendu = conv.tour, prenoms[1]
            else:
                q = simples[hasard.randrange(len(simples))]
                tr = construire(ex, q, s)
                tours.append({"question": q["question"], "sorte": "simple", "texte": tr.get("texte"), "say": tr.get("say"),
                              "issue": tr["issue"], "attendu": q["answer"], "type": q["type"], "appels": tr.get("appels", [])})
        while conv.tour < tours_max - 1:               # un dialogue écarté a laissé un tour libre : une question simple
            s.nouveau_tour()
            q = simples[hasard.randrange(len(simples))]
            tr = construire(ex, q, s)
            tours.append({"question": q["question"], "sorte": "simple", "texte": tr.get("texte"), "say": tr.get("say"),
                          "issue": tr["issue"], "attendu": q["answer"], "type": q["type"], "appels": tr.get("appels", [])})
        s.nouveau_tour()
        if personnel:
            tours.append(tour_rappel_personnel(ex, s, cles[0][0], cles[0][3], cles[0][4], attendu, tour_attendu))
        else:
            tours.append(tour_rappel_film(ex, s, FILM[2], premier[1], attendu_film, 1))
        for k, x in enumerate(tours, 1):
            x["tour"] = k
    finally:
        conv.fermer()
    return {"type": "conversation", "numero": numero, "question": f"conversation {numero}", "tours": tours,
            "textes": [x["texte"] for x in tours if x.get("texte") and x["sorte"] != "simple"],
            "issue": tours[-1]["issue"], "personnel": personnel}


_TRAVAIL: dict = {}


def _initialiser(chemin_base: str, chemin_graphies: str, chemin_titres: str | None, egalites: str = "refus", plan2: bool = False) -> None:
    import takalaya
    base = takalaya.Archive.open(chemin_base)
    titres = Path(chemin_titres).read_text(encoding="utf-8").splitlines() if chemin_titres else []
    EGALITES["mode"] = egalites
    _TRAVAIL["ex"] = Executeur(base, Graphies.depuis_fichier(Path(chemin_graphies)), titres=titres, natures=egalites != "refus",
                               chemins=plan2, generiques=plan2)


def _construire(q) -> dict:
    if isinstance(q, int):                   # une conversation longue (plan 2) : son numéro
        try:
            p = _TRAVAIL["pools"]
            return conversation_longue(_TRAVAIL["ex"], q, p["simples"], p["composees"], p["films"])
        except Exception as erreur:
            return {"type": "conversation", "numero": q, "question": f"conversation {q}", "issue": "erreur", "erreur": repr(erreur)}
    try:
        if _TRAVAIL.get("dialogues") and _TRAVAIL.get("plan2"):
            return dialogue_plan2(_TRAVAIL["ex"], q) or {"question": q["question"], "type": q["type"], "attendu": q["answer"],
                                                         "issue": "hors_politique"}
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
    p.add_argument("--plan2", action="store_true", help="plan 2 (PLAN-REFLEXION §12) : chemins de calque, requêtes génériques, conversation "
                   "rangée dans takalaya (les dialogues relisent le premier tour par `recall`)")
    p.add_argument("--conversations", type=int, default=0, help="plan 2 : N conversations de 20 tours au lieu des trajectoires")
    p.add_argument("--premiere", type=int, default=0, help="le numéro de la première conversation (graine)")
    args = p.parse_args(argv)
    _TRAVAIL["dialogues"] = args.dialogues
    _TRAVAIL["plan2"] = args.plan2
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
    if args.conversations:
        # les réserves de questions des conversations longues : toutes (questions simples), les composées (dialogues), et les films dont
        # la chaîne commence par director (le film préféré : l'entité telle que la question l'écrit, le réalisateur des preuves)
        composees = [q for q in questions if q["type"] == "compositional"]
        films = []
        for q in composees:
            e = chaines(q)
            if e and len(e[0][1]) == 2 and e[0][1][0] == "director":
                attendu = (chaine_de_la_question(q, e[0][0], False) or [(None, None)])[0][1]
                if attendu:
                    films.append((e[0][0], attendu))
        _TRAVAIL["pools"] = {"simples": questions, "composees": composees, "films": films}
        print(f"  conversations : {args.conversations:,} ; réserves : {len(questions):,} simples, {len(composees):,} composées, "
              f"{len(films):,} films", flush=True)
        questions = list(range(args.premiere, args.premiere + args.conversations))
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
    with ctx.Pool(args.processus, initializer=_initialiser, initargs=(str(args.base), str(graphies), f"{args.corpus}.titres.txt", args.egalites,
                                                                      args.plan2)) as pool, \
            gzip.open(args.sortie, "wt", encoding="utf-8") as f:
        for n, tr in enumerate(pool.imap(_construire, questions, chunksize=32)):
            issues[tr["issue"]] += 1
            if tr.get("departages"):
                departages[tr["issue"]] += 1
            par_type.setdefault(tr["type"], Counter())[tr["issue"]] += 1
            f.write(json.dumps(tr, ensure_ascii=False) + "\n")
            if (n + 1) % 10000 == 0:
                print(f"  {n + 1:,} · {time.time() - t0:.0f} s · {dict(issues)}", flush=True)
    resume = {"questions": len(questions), "egalites": args.egalites, "plan2": args.plan2, "conversations": args.conversations,
              "issues": dict(issues),
              "departagees": dict(departages), "par_type": {k: dict(v) for k, v in par_type.items()},
              "duree_s": round(time.time() - t0), "base": str(args.base), "jeu": str(args.jeu)}
    Path(str(args.sortie).replace(".jsonl.gz", ".resume.json")).write_text(json.dumps(resume, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(resume, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
