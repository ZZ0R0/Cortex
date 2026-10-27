#!/usr/bin/env python3
"""L'interface générative : la couche qui met en phrase ce que takalaya et le répondeur ont trouvé (PLAN-INTELLECT §2.4 pièce 5, §8.6).

    .venv/bin/python poc/intellect/interface_generative.py --fait "Kátia Lund|date of birth|1966-03-13" --fait "Kátia Lund|occupation|film director"
    .venv/bin/python poc/intellect/interface_generative.py --question "Who is the mother of the director of film Polish-Russian War?" \\
        --fait "Polish-Russian War|director|Xawery Żuławski" --fait "Xawery Żuławski|mother|Małgorzata Braunek"
    .venv/bin/python poc/intellect/interface_generative.py --trace poc/data/jeux/2wiki/dev.json.compose.2wiki-contextes.jsonl --limite 5

À quoi ça sert : le répondeur rend des faits (une chaîne de sauts sur takalaya) et une réponse ; l'interface en fait une phrase anglaise.
Elle ne SAIT rien : un petit modèle entraîné de zéro (`interface_modele.py`, 52 M de paramètres) écrit les phrases d'un faisceau, chacune
est relue (`interface_verifier.py` : les noms, dates et nombres doivent venir des faits ; le lecteur V2 ne doit y lire aucun fait absent
des faits), la première qui passe sort ; si aucune ne passe, c'est la phrase du gabarit (`interface_questions.py`), qui ne dit que les
faits par construction. Un fait inconnu (objet « ? ») donne un refus qui nomme ce qui manque (« I don't know who John V, Prince of
Anhalt-Zerbst's father is. »), jamais « il n'en a pas » (§8.5.7).

Exemple : `mettre_en_phrase("Who is the mother of the director of film Polish-Russian War?", [("Polish-Russian War", "director",
"Xawery Żuławski"), ("Xawery Żuławski", "mother", "Małgorzata Braunek")])` → (« The director of Polish-Russian War is Xawery Żuławski,
whose mother is Małgorzata Braunek. », True).

Les faits : (sujet, relation, objet), relation au nom Wikidata (« date of birth », « director », « country of citizenship ») ; une date en
AAAA, AAAA-MM ou AAAA-MM-JJ, ou à la façon de takalaya (20030000.0, « 2003-00-00 », « 1516-06-12 ») ; « ? » pour un objet inconnu.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from intellect.interface_jeu import cle, entree_des_faits, nom_du_sujet  # noqa: E402
from intellect.interface_questions import (INCONNU, _phrase, conclusion_des_faits, entree_de_question, est_date_iso,  # noqa: E402
                                           phrase_de_reponse, rendre_chaine)

_MODELE = None
_VERIFICATEUR = None


def modele():
    global _MODELE
    if _MODELE is None:
        from intellect.interface_modele import InterfaceGenerative
        _MODELE = InterfaceGenerative.charger()
    return _MODELE


def verificateur():
    global _VERIFICATEUR
    if _VERIFICATEUR is None:
        from intellect.interface_verifier import Verificateur
        _VERIFICATEUR = Verificateur.charger()
    return _VERIFICATEUR


def valeur_normalisee(valeur) -> str:
    """Une valeur de fait dans la forme de l'entrée : 20030000.0 → « 2003 » ; « 1516-06-12 » reste ; « 1932-00-00 » → « 1932 » ; None →
    « ? » ; un nom reste tel quel."""
    if valeur is None:
        return INCONNU
    if isinstance(valeur, (int, float)) and 1e5 < abs(valeur) < 1e9:
        entier = int(valeur)
        annee, mois, jour = entier // 10000, entier // 100 % 100, entier % 100
        return f"{annee:04d}" + (f"-{mois:02d}" if mois else "") + (f"-{jour:02d}" if mois and jour else "")
    texte = str(valeur).strip()
    m = re.fullmatch(r"(-?\d{3,4})-(\d{2})-(\d{2})", texte)
    if m:
        annee, mois, jour = m.group(1), int(m.group(2)), int(m.group(3))
        return annee + (f"-{mois:02d}" if mois else "") + (f"-{jour:02d}" if mois and jour else "")
    return texte


def normaliser(faits) -> list[tuple[str, str, str]]:
    return [(valeur_normalisee(s), str(r), valeur_normalisee(o)) for s, r, o in faits]


VERBES_AU_PASSE = {"die": "died", "study": "studied", "work": "worked", "live": "lived", "come": "came", "win": "won", "go": "went",
                   "graduate": "graduated", "marry": "married", "get": "got", "receive": "received", "release": "released",
                   "have": "had", "make": "made", "teach": "taught", "write": "wrote", "leave": "left", "become": "became", "take": "took",
                   "find": "found", "begin": "began", "be": "was", "do": "did", "give": "gave", "play": "played", "stay": "stayed"}
VERBES_A_LA_TROISIEME = {"have": "has", "go": "goes", "do": "does", "study": "studies", "be": "is"}
# les verbes à la base que les questions de 2Wiki emploient après « did / does / do » (« When did X die? », « Did the bands X and Y
# originate from the same country? ») ; les mots qui suivent le verbe en fin de question (« graduate from », « work at »)
VERBES_DE_QUESTION = frozenset("""die study work live come win go graduate marry get receive release have make teach write leave become
take find begin give play stay originate share hail belong attend retire perform direct found start end serve join own""".split())
PARTICULES_FINALES = frozenset("from at in of for with to on by".split())
# ce qui, en fin de question avec « is / was », se place après l'auxiliaire : « Where was X born? » → « where X was born »
MOTS_APRES_AUXILIAIRE = frozenset("""born died buried released located founded established educated based published formed opened
made directed written produced named from in at of for by""".split())


def _conjuguer(verbe: str, auxiliaire: str) -> str:
    """Le verbe à la base mis au temps de l'auxiliaire retiré : (die, did) → died ; (have, does) → has ; (work, do) → work."""
    v = verbe.lower()
    if auxiliaire == "did":
        if v in VERBES_AU_PASSE:
            return VERBES_AU_PASSE[v]
        return v + "d" if v.endswith("e") else v[:-1] + "ied" if v.endswith("y") and v[-2:-1] not in "aeiou" else v + "ed"
    if auxiliaire == "does":
        if v in VERBES_A_LA_TROISIEME:
            return VERBES_A_LA_TROISIEME[v]
        return v + "es" if v.endswith(("s", "sh", "ch", "x", "o")) else v[:-1] + "ies" if v.endswith("y") and v[-2:-1] not in "aeiou" \
            else v + "s"
    return v


def question_indirecte_du_texte(question: str) -> str:
    """Une question directe en question indirecte, pour un refus sans aucun fait (« I don't know … »). Les formes des questions de 2Wiki :
    - « Who is the mother of X? » → « who the mother of X is » ; « What nationality is X? » → « what nationality X is » ;
    - « Where was X born? » → « where X was born » ; « Where was the director of film Zorbek died? » (la tournure fautive de 2Wiki) →
      « where the director of film Zorbek died » ; « Where was the place of burial of X? » → « where X is buried » ;
    - « When did X die? » → « when X died » ; « Where did X graduate from? » → « where X graduated from » ; « Where does X work at? » →
      « where X works at » ;
    - le mot interrogatif sujet reste tel quel : « Who died first, A or B? » → « who died first, A or B » ; « Which film whose director
      is younger, A or B? » → « which film has the director who is younger, A or B » ;
    - une question fermée : « Are X and Y both from the same country? » → « whether X and Y are both from the same country » ; « Did the
      bands X and Y originate from the same country? » → « whether the bands X and Y originated from the same country » ; « Was A or B
      born first? » → « who was born first, A or B » ;
    - une autre tournure : « the answer to the question "…" »."""
    q = " ".join(question.strip().rstrip("?").split())
    if not q:
        return "the answer"
    # « Where was the place of burial / death / birth of X »
    m = re.match(r"^Where (?:is|was) the place of (burial|death|birth) of (.+)$", q)
    if m:
        return {"burial": f"where {m.group(2)} is buried", "death": f"where {m.group(2)} died", "birth": f"where {m.group(2)} was born"}[
            m.group(1)]
    # « Was A or B born first »
    m = re.match(r"^(?:Was|Were|Is) (.+?) or (.+?) (born|died?|released) (first|earlier|later|more recently)$", q)
    if m:
        verbe = "died" if m.group(3).startswith("die") else "was " + m.group(3)
        return f"who {verbe} {m.group(4)}, {m.group(1)} or {m.group(2)}"
    # les questions fermées : le sujet est tout ce qui précède le prédicat (« from the same country », « both located in the same
    # country », « of the same nationality ») ; « Are the directors of both films X and Y from the same country » → sujet « the directors
    # of both films X and Y »
    m = re.match(r"^(Are|Is|Was|Were)\s+(.+)$", q)
    if m:
        aux, reste = m.group(1).lower(), m.group(2)
        for motif in (r"^(.+?),?\s+((?:both\s+)?(?:from|located in|located|of|in|based in)\s+the same\b.*)$",
                      r"^(.+?),?\s+((?:both\s+)?the same\b.*)$", r"^(.+?),?\s+((?:both\s+)?(?:directed|born|from|located)\b.*)$"):
            c = re.match(motif, reste)
            if c:
                return f"whether {c.group(1)} {aux} {c.group(2)}"
        return f'the answer to the question "{question.strip()}"'
    m = re.match(r"^(Do|Does|Did)\s+(.+)$", q)
    if m:
        aux, mots = m.group(1).lower(), m.group(2).split(" ")
        for k, w in enumerate(mots):
            if k > 0 and w in VERBES_DE_QUESTION:
                sujet = " ".join(mots[:k]).rstrip(",")
                return f"whether {sujet} {_conjuguer(w, aux)} {' '.join(mots[k + 1:])}".strip()
        return f'the answer to the question "{question.strip()}"'
    # une comparaison « …, A or B » : le mot interrogatif est le sujet (« Which album was released first, A or B », « Who is older, A or
    # B ») : la question se dit telle quelle
    m = re.match(r"^(Who|Which|What)\b(.*,\s+.+\s+or\s+.+)$", q)
    if m:
        reste = re.sub(r"^(\s+\w+) whose (\w+) (is|was) ", r"\1 has the \2 who \3 ", m.group(2))
        return m.group(1).lower() + reste
    # « Who was born first out of A and B », « Who is older between A and B » : le mot interrogatif est le sujet
    if re.match(r"^(?:Who|Which(?: \w+)?) (?:is|was|were|are) (?:born|older|younger|released|founded|established|published|opened)\b", q):
        return q[:1].lower() + q[1:]
    # le mot interrogatif (et son nom : « what nationality », « which award ») suivi d'un auxiliaire
    m = re.match(r"^(Who|Whom|What|Where|When|Which|Why|How)((?:\s+(?:[a-z]+))??)\s+(is|was|are|were|did|does|do)\s+(.+)$", q)
    if m:
        wh = (m.group(1).lower() + m.group(2)).strip()
        aux, reste = m.group(3), m.group(4)
        mots = reste.split(" ")
        if aux in ("did", "does", "do"):
            # le verbe : le dernier mot (avant les particules de fin) qui est un verbe à la base
            # (le dernier verbe à la base : « Where did X go to prison » → « go » ; « graduate from » → « graduate »)
            k = max([i for i, w in enumerate(mots) if w in VERBES_DE_QUESTION and i > 0] or [0])
            if k > 0:
                return f"{wh} {' '.join(mots[:k])} {_conjuguer(mots[k], aux)} {' '.join(mots[k + 1:])}".strip()
            return f'the answer to the question "{question.strip()}"'
        # « was died » : la tournure fautive (« Where was X died? ») → « X died »
        if mots[-1] == "died":
            return f"{wh} {' '.join(mots[:-1])} died"
        if len(mots) > 1 and mots[-1] in MOTS_APRES_AUXILIAIRE:
            return f"{wh} {' '.join(mots[:-1])} {aux} {mots[-1]}"
        return f"{wh} {reste} {aux}"
    # le mot interrogatif est le sujet (« Who died first, A or B », « Which film came out first, A or B », « Which country the
    # director of film X is from ») : la question se dit telle quelle
    m = re.match(r"^(Who|Which|What)\b(.*)$", q)
    if m:
        reste = re.sub(r"^(\s+\w+) whose (\w+) (is|was) ", r"\1 has the \2 who \3 ", m.group(2))
        return m.group(1).lower() + reste
    return f'the answer to the question "{question.strip()}"'


def phrase_gabarit(question: str | None, faits: list[tuple[str, str, str]], reponse: str | None = None,
                   type_question: str | None = None) -> str:
    """La phrase du gabarit (le repli) : pour une question, `phrase_de_reponse` ; sans question, la chaîne des faits."""
    if not faits:
        return _phrase(f"I don't know {question_indirecte_du_texte(question)}") if question else "I don't know."
    if question:
        return phrase_de_reponse(question, reponse, faits, type_question)
    if any(INCONNU in (s, o) for s, _, o in faits):
        from intellect.interface_questions import refus
        return refus(faits)
    return _phrase(rendre_chaine(faits))


def reponse_implicite(question: str | None, faits: list[tuple[str, str, str]], reponse: str | None) -> str | None:
    """La réponse quand l'appelant ne la donne pas : l'objet du dernier fait d'une chaîne complète (la réponse d'une question composée) ;
    rien si un fait est inconnu."""
    if reponse is not None or not question or not faits:
        return reponse
    if any(INCONNU in (s, o) for s, _, o in faits):
        return None
    return faits[-1][2]


def relation_brute(relation: str) -> bool:
    """Un rôle de takalaya, pas une relation Wikidata : « agent→lieu(bear) », « →possession », « ~closest~ », « closest » → vrai ;
    « place of birth » → faux."""
    return "→" in relation or "~" in relation or relation in ("closest", "step", "lie")


def mettre_en_phrases(demandes: list[dict], largeur: int = 5) -> list[dict]:
    """Met en phrase un lot de demandes {question?, faits, reponse?, type?} ; rend pour chacune {phrase, verifiee, source (« modele »,
    « gabarit », « refus sans fait »), rang (dans le faisceau), candidats [(phrase, vérifiée, inventions)], relecture (celle de la
    phrase rendue)}."""
    from intellect.interface_verifier import Entree
    preparees = []
    for d in demandes:
        faits = normaliser(d.get("faits") or [])
        question = d.get("question")
        reponse = reponse_implicite(question, faits, None if d.get("reponse") is None else valeur_normalisee(d.get("reponse")))
        if question and any(INCONNU in (s, o) for s, _, o in faits):
            reponse = None
        # une comparaison : la conclusion que les faits donnés imposent ; si le répondeur en a rendu une autre, la phrase dit celle des
        # faits (une phrase ne doit pas se contredire : « Yes: A is a citizen of Germany and B is a citizen of United States ») et le
        # désaccord est rendu à l'appelant (`desaccord`) au lieu d'être caché
        desaccord = None
        conclusion = conclusion_des_faits(question, faits) if question else None
        if conclusion is not None and reponse is not None and cle(conclusion) != cle(reponse):
            desaccord = {"reponse_du_repondeur": reponse, "reponse_des_faits": conclusion}
            reponse = conclusion
        entree = entree_de_question(question, reponse, faits) if question else entree_des_faits(faits, "nom")
        preparees.append({"faits": faits, "question": question, "reponse": reponse, "entree": entree, "type": d.get("type"),
                          "desaccord": desaccord})
    # un fait dont la relation n'est pas une relation Wikidata (un rôle brut de takalaya laissé par le marcheur : « agent→lieu(bear) »,
    # « →possession », « closest ») : le modèle n'en a jamais vu, il le traduit en relation connue (« who is a citizen of Turlock,
    # California » pour « agent→lieu(bear) ») et la relecture ne peut pas le vérifier ; seul le gabarit le dit tel quel
    avec_faits = [k for k, p in enumerate(preparees) if p["faits"] and not any(relation_brute(r) for _, r, _ in p["faits"])]
    faisceaux = modele().ecrire([preparees[k]["entree"] for k in avec_faits], largeur=largeur) if avec_faits else []
    candidats: dict[int, list[str]] = {k: f for k, f in zip(avec_faits, faisceaux)}
    # la relecture de toutes les phrases du faisceau et du gabarit, en un lot
    a_relire, qui = [], []
    for k, p in enumerate(preparees):
        p["gabarit"] = phrase_gabarit(p["question"], p["faits"], p["reponse"], p["type"])
        for rang, phrase in enumerate(candidats.get(k, []) + [p["gabarit"]]):
            a_relire.append((phrase, Entree(p["faits"], p["question"])))
            qui.append((k, rang))
    relectures = verificateur().relire([a for a, _ in a_relire], [e for _, e in a_relire])
    par_demande: dict[int, list] = {}
    for (k, rang), r in zip(qui, relectures):
        par_demande.setdefault(k, []).append(r)
    sortie = []
    for k, p in enumerate(preparees):
        rs = par_demande.get(k, [])
        modeles, gabarit = rs[:-1], rs[-1] if rs else None
        # la première phrase vérifiée qui n'omet rien ; sinon la vérifiée qui omet le moins (à égalité, la mieux classée du faisceau)
        verifiees = [(len(r.omissions), rang, r) for rang, r in enumerate(modeles) if r.verifiee]
        choisie = min(verifiees, key=lambda x: (x[0], x[1]))[1:] if verifiees else None
        if not p["faits"]:
            resultat = {"phrase": p["gabarit"], "verifiee": bool(gabarit and gabarit.verifiee), "source": "refus sans fait", "rang": None,
                        "relecture": gabarit}
        elif choisie:
            resultat = {"phrase": choisie[1].phrase, "verifiee": True, "source": "modele", "rang": choisie[0], "relecture": choisie[1]}
        else:
            resultat = {"phrase": p["gabarit"], "verifiee": bool(gabarit and gabarit.verifiee), "source": "gabarit", "rang": None,
                        "relecture": gabarit}
        resultat["candidats"] = [(r.phrase, r.verifiee, r.inventions_mots + [" ".join(map(str, x)) for x in r.inventions_relues]
                                  + [f"{a}, {b} (juxtaposition)" for a, b in r.juxtapositions] + r.contradictions + r.defauts)
                                 for r in modeles]
        resultat["desaccord"] = p["desaccord"]
        resultat["reponse"] = p["reponse"]
        resultat["entree"] = p["entree"]
        resultat["faits"] = p["faits"]
        sortie.append(resultat)
    return sortie


def mettre_en_phrase(question: str | None, faits, reponse: str | None = None, type_question: str | None = None) -> tuple[str, bool]:
    """La phrase d'une question et de ses faits, et si elle a passé la relecture. Voir le docstring du module."""
    r = mettre_en_phrases([{"question": question, "faits": faits, "reponse": reponse, "type": type_question}])[0]
    return r["phrase"], r["verifiee"]


# ── les traces de compose.py : sauts → faits ──
SAUT_RELATION = {"director": "director", "naissance": "date of birth", "mort": "date of death", "publication": "publication date",
                 "lieu_bear": "place of birth", "lieu_die": "place of death", "father": "father", "mother": "mother", "spouse": "spouse",
                 "child": "child", "sibling": "sibling", "performer": "performer", "composer": "composer",
                 "travail_formation": "educated at", "sepulture": "place of burial", "recompense": "award received",
                 "cause_mort": "cause of death", "uncle": "uncle", "sibling-in-law": "sibling-in-law", "stepparent": "stepparent"}


def relation_du_pays(question: str, rang: int) -> str:
    """Le saut « pays » de compose lit la nationalité d'une personne ou le pays d'une œuvre ou d'un lieu : « country of origin » pour un
    film juste après l'entité, « country » pour un lieu, « country of citizenship » sinon."""
    q = question.lower()
    if rang == 1 and re.search(r"\b(film|movie|films|movies)\b", q) and "director" not in q:
        return "country of origin"
    if rang == 1 and re.search(r"\b(located|village|villages|places|city|town)\b", q):
        return "country"
    return "country of citizenship"


def graphie(nom: str, textes: list[str]) -> str:
    """La graphie d'origine d'un nom de la base (en minuscules, sans ponctuation) retrouvée dans des textes : « xawery żuławski » →
    « Xawery Żuławski » ; « ernest i prince of anhalt dessau » → « Ernest I, Prince of Anhalt-Dessau » ; pas trouvé : les mots en
    majuscule initiale."""
    mots = re.findall(r"\w+", nom or "")
    if not mots:
        return nom
    motif = re.compile(r"(?<!\w)" + r"[\W_]{1,3}".join(re.escape(m) for m in mots) + r"(?!\w)", re.I)
    for t in textes:
        m = motif.search(t or "")
        if m:
            return m.group()
    return " ".join(m[:1].upper() + m[1:] for m in nom.split())


def faits_de_trace(trace: dict, textes: list[str]) -> tuple[list[tuple[str, str, str]], str | None]:
    """Les faits d'une trace de compose.py (ses sauts) et la réponse, noms remis dans leur graphie (`graphie`). Exemple : sauts entite
    « polish-russian war (film) », director « xawery żuławski », mother « małgorzata braunek » → [(Polish-Russian War, director, Xawery
    Żuławski), (Xawery Żuławski, mother, Małgorzata Braunek)], « Małgorzata Braunek »."""
    faits: list[tuple[str, str, str]] = []
    courant = None
    rang = 0
    for s in trace.get("sauts", []):
        if s["saut"] == "entite":
            courant = graphie(nom_du_sujet(s.get("texte") or s.get("nom") or ""), textes)
            rang = 0
            continue
        rang += 1
        relation = relation_du_pays(trace["question"], rang) if s["saut"] == "pays" else SAUT_RELATION.get(s["saut"], s["saut"])
        if relation == "comparaison":
            continue
        resultat = s.get("resultat")
        if isinstance(resultat, (int, float)):
            objet = valeur_normalisee(resultat)
        elif resultat is None:
            objet = INCONNU
        else:
            objet = graphie(str(resultat), textes)
        faits.append((courant if courant is not None else INCONNU, relation, objet))
        courant = objet if objet != INCONNU else INCONNU
    reponse = trace.get("reponse")
    if reponse is not None and not est_date_iso(str(reponse)):
        if cle(str(reponse)) in ("yes", "no"):
            reponse = cle(str(reponse))
        else:
            reponse = next((o for _, _, o in faits if cle(o) == cle(str(reponse))), None) or \
                next((s for s, _, _ in faits if cle(s) == cle(str(reponse))), None) or graphie(str(reponse), textes)
    elif reponse is not None:
        reponse = valeur_normalisee(str(reponse))
    return faits, reponse


# ── les marches du marcheur appris (`marcheur.py`) : « a —rôle→rôle(tête)→ b ▪ ‖ … ⇒ « réponse » » → faits ──
ROLE_RELATION = {"patient→agent(direct)": "director", "→naissance": "date of birth", "→mort": "date of death",
                 "→publication": "publication date", "→pays": "country", "→nationalite": "country of citizenship",
                 "enfant→pere(parent)": "father", "enfant→mere(parent)": "mother", "enfant→parent(parent)": "parent",
                 "epoux→epoux(conjoint)": "spouse", "→lieu_naissance": "place of birth", "→lieu_mort": "place of death",
                 "parent→enfant(parent)": "child", "pere→enfant(parent)": "child", "mere→enfant(parent)": "child",
                 "membre→membre(frere_soeur)": "sibling", "patient→agent(perform)": "performer", "patient→agent(write)": "author",
                 "patient→agent(record)": "performer", "patient→moment(direct)": "publication date", "→moment": "point in time",
                 "→identite": "instance of", "→sepulture": "place of burial", "→recompense": "award received"}
SAUT_DU_MARCHEUR = re.compile(r"\s*—(.*?)→→?\s+")


def faits_du_marcheur(ligne: dict, textes: list[str]) -> tuple[list[tuple[str, str, str]], str | None]:
    """Les faits d'une marche du marcheur appris et sa réponse. Un saut dont le rôle n'a pas de relation Wikidata (`ROLE_RELATION`) garde le
    nom du rôle (« lie », « ~closest~ ») : l'interface le dit tel quel, elle n'invente pas ce qu'il voulait dire. Exemple : « el extraño
    viaje —patient→agent(direct)→ fernando fernán gómez —→naissance→→ 1921-08-28 ▪ » → [(El extraño viaje, director, Fernando Fernán
    Gómez), (Fernando Fernán Gómez, date of birth, 1921-08-28)]."""
    marche = ligne.get("marche") or ""
    chaines = marche.split(" ⇒ ")[0]
    faits = []
    for chaine in chaines.split(" ‖ "):
        chaine = chaine.replace("▪", "").strip()
        morceaux = SAUT_DU_MARCHEUR.split(chaine)
        if len(morceaux) < 3:
            continue
        courant = graphie(morceaux[0].strip(), textes)
        for role, cible in zip(morceaux[1::2], morceaux[2::2]):
            relation = ROLE_RELATION.get(role.strip(), role.strip().strip("~"))
            objet = valeur_normalisee(cible.strip()) if re.fullmatch(r"-?\d{3,4}-\d{2}-\d{2}", cible.strip()) else \
                graphie(cible.strip(), textes)
            faits.append((courant, relation, objet))
            courant = objet
    reponse = ligne.get("reponse")
    if reponse is not None:
        reponse = cle(reponse) if cle(reponse) in ("yes", "no") else valeur_normalisee(reponse)
        reponse = next((x for f in faits for x in (f[2], f[0]) if cle(x) == cle(reponse)), reponse)
    return faits, reponse


def textes_de_question(q: dict) -> list[str]:
    """Les titres et les phrases des paragraphes de contexte d'une question de 2Wiki, puis la question : là où les noms de la base
    retrouvent leur graphie (le contexte d'abord : la question met une majuscule à chaque mot, « The Mask Of Fu Manchu »)."""
    return [t for titre, phrases in q.get("context", []) for t in [titre] + list(phrases)] + [q["question"]]


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--question")
    p.add_argument("--reponse")
    p.add_argument("--fait", action="append", default=[], help="« sujet|relation|objet »")
    p.add_argument("--trace", type=Path, help="un fichier de traces de compose.py (jsonl)")
    p.add_argument("--jeu", type=Path, default=RACINE_POC / "data" / "jeux" / "2wiki" / "dev.json")
    p.add_argument("--limite", type=int, default=10)
    p.add_argument("--details", action="store_true")
    args = p.parse_args(argv)
    if args.trace:
        questions = {q["question"]: q for q in json.load(open(args.jeu, encoding="utf-8"))}
        demandes = []
        for ligne in list(open(args.trace, encoding="utf-8"))[:args.limite]:
            t = json.loads(ligne)
            faits, reponse = faits_de_trace(t, textes_de_question(questions.get(t["question"], {"question": t["question"]})))
            demandes.append({"question": t["question"], "faits": faits, "reponse": reponse, "type": t.get("type")})
        for d, r in zip(demandes, mettre_en_phrases(demandes)):
            print(f"{d['question']}\n  → {r['phrase']}   [{r['source']}, vérifiée : {r['verifiee']}]")
            if r["desaccord"]:
                print(f"    désaccord : le répondeur a rendu « {r['desaccord']['reponse_du_repondeur']} », les faits donnent "
                      f"« {r['desaccord']['reponse_des_faits']} »")
            if args.details:
                print(f"    faits : {r['faits']}")
        return
    faits = [tuple(x.split("|")) for x in args.fait]
    r = mettre_en_phrases([{"question": args.question, "faits": faits, "reponse": args.reponse}])[0]
    print(r["phrase"])
    print(f"[{r['source']}, vérifiée : {r['verifiee']}]")
    if args.details:
        for c in r["candidats"]:
            print("  ", c)


if __name__ == "__main__":
    main()
