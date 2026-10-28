#!/usr/bin/env python3
"""Le banc de l'ingestion HORS de 2Wiki : les faits des sous-questions de MuSiQue, contre une base ingérée de leurs paragraphes (PLAN §8.9).

    .venv/bin/python poc/mesures/banc_musique.py --base poc/data/takalaya/musique-dev.rkyv \\
        --jeu poc/data/jeux/musique/musique_ans_v1.0_dev.jsonl --sortie poc/data/mesures/banc_musique \\
        --comparer poc/data/mesures/banc_extracteur.homonymes.faits.jsonl

À quoi ça sert : le banc de 2Wiki (`banc_extracteur.py`) mesure l'ingestion sur les paragraphes de 2Wiki — ceux sur lesquels les lecteurs
appris ont été entraînés et les règles écrites. Ce banc pose la même question sur des paragraphes que la chaîne n'a jamais vus : ceux du dev
de MuSiQue (21 100 paragraphes distincts, la source `musique-dev` de `vers_takalaya.py`).

Le corrigé. Une question de MuSiQue a une décomposition en sous-questions ; 2 304 des 6 404 sous-questions du dev ont la forme
« SUJET >> relation » (un triplet de Wikidata aligné sur une phrase par T-REx), avec la réponse et le paragraphe qui la porte. « #k » dans le
sujet est la réponse du pas k. Exemple : la question 1 du dev a « Green >> performer » → « Steve Hillage » (paragraphe 10), puis « #1 >> spouse »
→ « Miquette Giraudy » (paragraphe 5) : les deux faits sont (Green, performer, Steve Hillage) et (Steve Hillage, spouse, Miquette Giraudy).

Les verdicts, par fait :
- relation de la table du banc de 2Wiki (`RELATIONS_TAKALAYA` : 20 relations communes, mêmes noms de Wikidata, « place of birth » = « place
  of birth ») — le verdict de `Banc` tel quel : **écrit juste** (la base a le fait avec le rôle attendu : `bear{agent: S, lieu: O}` ou
  `S →lieu_naissance→ O`), avec le verdict strict (**juste et lu** : la valeur la plus comptée est la bonne), **écrit faux** (le rôle est là
  pour le sujet, vers un autre objet), **non écrit** ;
- relation absente de la table (« located in the administrative territorial entity », « headquarters location », « author »…) — le critère
  générique : **relié non typé** si le sujet et l'objet sont reliés directement par un lien ou un événement quelconque (`Banc.relies_autrement`),
  ou si l'un est la même chose écrite autrement que l'autre ou son englobant (`dans` : « mesquite →dans→ clark county ») ; **non relié** sinon ;
- à part, pour les deux familles : **sujet non résolu** (le nom du sujet n'est aucune notion de la base), **objet non résolu**, et **absent du
  paragraphe** (l'objet n'apparaît pas dans le paragraphe de support, sous aucune de ses écritures tolérées : le corrigé ne peut pas exiger le
  fait). Un fait écrit juste est compté juste même si l'objet n'est pas dans le paragraphe (la base l'a lu ailleurs).

La mesure faible des sous-questions en phrase libre (« When was Steve Hillage born? », 4 100 sous-questions sans triplet) : la réponse est-elle
une notion de la base, reliée directement (même critère que « relié non typé ») à une entité nommée de la sous-question ? Les entités nommées
sont les suites de mots à majuscule de la sous-question (après substitution des « #k »), et les réponses substituées elles-mêmes.

Ce qu'il écrit : `<sortie>.json` (tout), `<sortie>.famille2wiki.json` (les relations de 2Wiki au format de `banc_extracteur.py`, pour
`tableau.py --banc`), `<sortie>.txt` (le lisible : global, par famille, par relation, trois exemples par case, et la
comparaison avec 2Wiki sur les relations communes si `--comparer`), `<sortie>.faits.jsonl` (un verdict par fait) et
`<sortie>.libres.jsonl` (un verdict par sous-question libre).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE_POC))

from mesures.banc_extracteur import RELATIONS_TAKALAYA, Banc, phrase_contient, titres_apparentes  # noqa: E402

DONNEES = RACINE_POC / "data"
VERDICTS_TABLE = ("écrit juste", "écrit faux", "non écrit")
VERDICTS_GENERIQUES = ("relié non typé", "non relié")
VERDICTS_A_PART = ("sujet non résolu", "objet non résolu", "absent du paragraphe")
VERDICTS = VERDICTS_TABLE + VERDICTS_GENERIQUES + VERDICTS_A_PART
FAMILLE_2WIKI, FAMILLE_AUTRES = "relations de 2Wiki", "autres relations"
# Les noms de relation de MuSiQue sont ceux de Wikidata, comme ceux de 2Wiki : la correspondance est l'identité (vérifié le 26 octobre 2026
# sur les 79 relations du dev : 20 sont dans la table, sous le même nom). Une entrée ici traduirait un nom de MuSiQue vers celui de la table.
CORRESPONDANCE_RELATIONS: dict[str, str] = {}
# pas après une initiale (« Frank R. Strayer ») ni une abréviation courante (« St. Louis », « Dr. Who »)
FIN_DE_PHRASE = re.compile(r"(?<=[.!?])(?<!\b[A-Z]\.)(?<!\b(?:Mr|Dr|St|Jr|Sr|No|Mt|Ms)\.)(?<!\bMrs\.)\s+(?=[A-Z0-9\"“(])")
REFERENCE_DE_PAS = re.compile(r"#(\d+)")
# une suite de mots à majuscule (« Steve Hillage », « University of Cambridge », « The Walt Disney Company »), mots outils permis à l'intérieur
ENTITE_NOMMEE = re.compile(r"(?:[A-Z0-9][\w'’.\-]*)(?:\s+(?:(?:of|the|de|du|la|le|von|van|and|for|in|on|&)\s+)*[A-Z0-9][\w'’.\-]*)*")
MOTS_INTERROGATIFS = frozenset({"When", "What", "Who", "Whom", "Whose", "Which", "Where", "Why", "How", "In", "On", "At", "The", "A", "An", "Is",
                                "Was", "Were", "Did", "Does", "Do", "Are", "From", "By", "For", "To", "As", "Of", "If", "Since", "After",
                                "Before", "During", "Until", "According", "Under", "What's", "Who's", "Name", "List"})


# ── le corrigé ──

def decouper_phrases(texte: str) -> list[str]:
    """Les phrases d'un paragraphe, coupées après « . ! ? » suivi d'une majuscule, d'un chiffre ou d'un guillemet.

    Exemple : « Mesquite is a U.S. city in Clark County. It is located … » → [« Mesquite is a U.S. city in Clark County. », « It is located … »]
    (« U.S. city » ne coupe pas : « city » est en minuscule ; « Frank R. Strayer » non plus : « R. » est une initiale)."""
    return [p for p in FIN_DE_PHRASE.split(texte.strip()) if p]


def substituer(texte: str, reponses: list[str]) -> str:
    """Remplace « #k » par la réponse du pas k (1 = le premier). Exemple : (« #1 >> spouse », [« Steve Hillage »]) → « Steve Hillage >> spouse »."""
    return REFERENCE_DE_PAS.sub(lambda m: reponses[int(m.group(1)) - 1] if 0 < int(m.group(1)) <= len(reponses) else m.group(0), texte)


def sous_questions(question: dict) -> list[dict]:
    """Les sous-questions d'une question de MuSiQue, « #k » substitués : [{pas, texte, triplet (sujet, relation, objet) ou None, reponse,
    support (l'indice du paragraphe), titre_support, texte_support}].

    Exemple : la question 1 du dev → [{pas: 1, texte: "Green >> performer", triplet: ("Green", "performer", "Steve Hillage"), support: 10,
    titre_support: "Green (Steve Hillage album)", …}, {pas: 2, texte: "Steve Hillage >> spouse", triplet: ("Steve Hillage", "spouse",
    "Miquette Giraudy"), …}].
    Ce qu'elle fait : parcourt la décomposition dans l'ordre ; la réponse de chaque pas est gardée pour substituer les « #k » des suivants ; une
    sous-question est un triplet si elle contient « >> » (le sujet à gauche, la relation à droite, traduite par `CORRESPONDANCE_RELATIONS`).
    """
    paragraphes = {p["idx"]: p for p in question.get("paragraphs", [])}
    reponses: list[str] = []
    out: list[dict] = []
    for pas, d in enumerate(question.get("question_decomposition", []), start=1):
        texte = substituer(d.get("question", ""), reponses)
        reponse = d.get("answer", "")
        support = d.get("paragraph_support_idx")
        p = paragraphes.get(support, {})
        triplet = None
        if ">>" in texte:
            sujet, relation = (x.strip() for x in texte.split(">>", 1))
            triplet = (sujet, CORRESPONDANCE_RELATIONS.get(relation, relation), reponse)
        out.append({"pas": pas, "texte": texte, "triplet": triplet, "reponse": reponse, "support": support,
                    "titre_support": p.get("title", ""), "texte_support": p.get("paragraph_text", "")})
        reponses.append(reponse)
    return out


def au_format_2wiki(question: dict) -> dict:
    """La question sous la forme qu'attend `Banc.verdict` : {question, context: [[titre, [phrases]]], evidences: [[s, r, o]]}.

    Exemple : la question 1 du dev → context = les vingt paragraphes découpés en phrases (`decouper_phrases`), evidences = [["Green",
    "performer", "Steve Hillage"], ["Steve Hillage", "spouse", "Miquette Giraudy"]]. `Banc` y lit le contexte pour résoudre un nom en la clé
    de son article (« Green » → « green (steve hillage album) » si la base a cette clé) et pour trouver la phrase porteuse."""
    return {"question": question.get("question", ""),
            "context": [[p["title"], decouper_phrases(p["paragraph_text"])] for p in question.get("paragraphs", [])],
            "evidences": [list(s["triplet"]) for s in sous_questions(question) if s["triplet"]]}


def objet_dans_le_paragraphe(objet: str, texte: str, relation: str = "") -> bool:
    """L'objet est-il écrit dans le paragraphe de support, sous l'une des écritures que tolère le banc de 2Wiki (`phrase_contient` :
    minuscules, sans parenthèse finale, partie avant la virgule, sans « the », nom de famille seul ; une date par son année et son mois) ?
    Exemple : (« Clark County », « Mesquite is a U.S. city in Clark County, Nevada ») → vrai ; (« United States », « … in Clark County, Nevada »)
    → faux (le paragraphe dit « U.S. », pas « United States » : le corrigé ne peut pas exiger que la base lise le pays ici)."""
    return phrase_contient(texte.lower(), objet, annee_seule=bool(RELATIONS_TAKALAYA.get(relation, {}).get("date")))


# ── le verdict ──

class BancMusique:
    """Le verdict d'un fait de MuSiQue contre la base : `Banc` pour les relations de la table, le critère générique pour les autres.

    Exemple : `BancMusique(base).verdict(q2, sous_question)` pour (Mesquite, located in the administrative territorial entity, Clark County)
    → {"verdict": "relié non typé", "famille": "autres relations", "base": ["mesquite →dans→ clark county"], …}.
    """

    def __init__(self, base) -> None:
        self.base = base
        self.banc = Banc(base)

    def resolu(self, nom: str, question2: dict) -> list[int]:
        """Les ids d'un nom dans la base, avec les mêmes règles que `Banc.verdict` : la clé d'article du contexte, le nom seul, et les titres
        du contexte qui sont une autre écriture du nom (`titres_apparentes` : « Hughesville » → l'article « Hughesville, Maryland », dont le
        nœud est « hughesville maryland »)."""
        titres = [t for t, _ in question2.get("context", [])]
        ids, _ = self.banc.resolveur.resoudre_dans_le_contexte(nom, titres, question2.get("question"))
        ids = ids + [i for i in self.banc.resolveur.resoudre(nom)[0] if i not in ids]
        if not re.search(r"\d", nom):
            ids += [i for t in titres_apparentes(nom, question2) for i in self.banc.resolveur.resoudre(t)[0] if i not in ids]
        return ids

    def relies(self, ids_a: list[int], nom_a: str, ids_b: list[int], nom_b: str | None) -> str:
        """Le premier lien ou événement qui relie directement A et B, ou "" : la même chose écrite autrement ou l'englobant (`dans`) d'abord
        (« mesquite →dans→ clark county » est absorbé par `Banc.etendre`, il ne serait plus vu comme un lien), puis `Banc.relies_autrement`."""
        a = self.banc.etendre(ids_a, nom_a)
        b = self.banc.etendre(ids_b, nom_b)
        if not a or not b:
            return ""
        commun = a & b
        if commun:
            return f"{nom_a} ≡ {self.base.render(next(iter(commun)))} (même nœud, alias ou englobant `dans`)"
        return self.banc.relies_autrement(a, b)

    def verdict(self, question2: dict, sq: dict) -> dict:
        """Le verdict d'un fait (une sous-question à triplet) ; rend le dictionnaire de `Banc.verdict` augmenté de la famille, du paragraphe
        de support et du verdict de ce banc (`VERDICTS`).

        La sous-question peut porter (PLAN §8.13, banc du jeu V2) `noms_objet` (la forme trouvée dans le texte, le titre), `exacts_objet` (les
        alias Wikidata) et `valeurs_vraies` (les autres valeurs vraies du sujet) : ils passent à `Banc.verdict`, et l'objet est « absent du
        paragraphe » seulement si ni son nom ni l'un de ses `noms_objet` n'y est écrit (« footballer » est écrit, « association football
        player » ne l'est pas) ; un alias seul ne suffit pas à le dire présent (« player » est écrit partout)."""
        sujet, relation, objet = sq["triplet"]
        famille = FAMILLE_2WIKI if relation in RELATIONS_TAKALAYA else FAMILLE_AUTRES
        noms, exacts = list(sq.get("noms_objet", ())), list(sq.get("exacts_objet", ()))
        v = self.banc.verdict(question2, sujet, relation, objet, noms_objet=noms, exacts_objet=exacts, valeurs_vraies=sq.get("valeurs_vraies"))
        v.update(famille=famille, verdict_2wiki=v["verdict"], titre_support=sq["titre_support"], texte_support=sq["texte_support"],
                 objet_dans_paragraphe=any(objet_dans_le_paragraphe(n, sq["texte_support"], relation) for n in [objet] + noms))
        if v["verdict"] == "écrit juste":
            if famille == FAMILLE_AUTRES:
                v["verdict"] = "relié non typé"
            return v
        if famille == FAMILLE_AUTRES:
            # `Banc.verdict` ne voit pas le cas « même nœud ou englobant » (les deux ensembles étendus se recouvrent)
            lien = self.relies(self.resolu(sujet, question2), sujet, self.resolu(objet, question2), objet)
            if lien:
                v.update(verdict="relié non typé", precision="générique", base=[lien])
                return v
        if not v["objet_dans_paragraphe"]:
            v["verdict"] = "absent du paragraphe"
        elif not self.resolu(sujet, question2):
            v["verdict"] = "sujet non résolu"
        elif not self.resolu(objet, question2):
            v["verdict"] = "objet non résolu"
        elif famille == FAMILLE_AUTRES:
            v["verdict"] = "non relié"
        elif v["verdict"] != "écrit faux":
            v["verdict"] = "non écrit"
        return v

    def verdict_libre(self, question2: dict, sq: dict) -> dict:
        """La mesure faible d'une sous-question en phrase libre : la réponse est-elle une notion reliée directement à une entité nommée ?

        Exemple : « When was Steve Hillage born? » → réponse « 2 August 1951 » ; entités [« Steve Hillage »] ; si la base a
        `steve hillage →naissance→ date{valeur: 19510802}` → « reliée ».
        Ce qu'elle fait : les entités nommées de la sous-question (`entites_nommees`) ; la réponse résolue (`resolu`) ; « réponse non
        résolue » si elle n'est aucune notion, « aucune entité résolue » si aucune entité ne l'est, « reliée » si une entité est reliée
        directement à la réponse (`relies`), « absent du paragraphe » si la réponse n'est pas écrite dans le paragraphe de support, « non
        reliée » sinon."""
        entites = entites_nommees(sq["texte"])
        reponse = sq["reponse"]
        out = {"texte": sq["texte"], "reponse": reponse, "entites": entites, "titre_support": sq["titre_support"],
               "objet_dans_paragraphe": objet_dans_le_paragraphe(reponse, sq["texte_support"]), "verdict": "", "base": ""}
        ids_reponse = self.resolu(reponse, question2) if reponse else []
        resolues = [(e, self.resolu(e, question2)) for e in entites]
        resolues = [(e, ids) for e, ids in resolues if ids]
        for e, ids in resolues:
            lien = self.relies(ids, e, ids_reponse, None if re.search(r"\d", reponse) else reponse) if ids_reponse else ""
            if lien:
                out.update(verdict="reliée", base=lien)
                return out
        if not ids_reponse:
            out["verdict"] = "réponse non résolue"
        elif not resolues:
            out["verdict"] = "aucune entité résolue"
        elif not out["objet_dans_paragraphe"]:
            out["verdict"] = "absent du paragraphe"
        else:
            out["verdict"] = "non reliée"
        return out


def entites_nommees(texte: str) -> list[str]:
    """Les entités nommées d'une sous-question libre : les suites de mots à majuscule, sans le mot interrogatif de tête.

    Exemple : « When was the University of Cambridge founded? » → [« University of Cambridge »] ; « Who is the spouse of Steve Hillage? »
    → [« Steve Hillage »] ; « What year did Grant Green release Grant's First Stand? » → [« Grant Green », « Grant's First Stand »]."""
    out: list[str] = []
    for m in ENTITE_NOMMEE.finditer(texte):
        mots = re.sub(r"['’]s?$", "", m.group(0).rstrip("?.,")).split()   # « Australia's » → « Australia »
        while mots and mots[0] in MOTS_INTERROGATIFS:
            mots = mots[1:]
        e = " ".join(mots).strip()
        if e and e not in out and not e.isdigit():
            out.append(e)
    return out


# ── la mesure ──

def mesurer(base, questions: list[dict], banc: BancMusique | None = None, faits: list | None = None, libres: list | None = None,
            exemples_max: int = 3) -> dict:
    """Les verdicts de tous les faits des questions, global, par famille, par relation, avec trois exemples par case ; la mesure faible des
    sous-questions libres. Avec `faits` / `libres` (des listes), chaque verdict y est ajouté avec le rang de sa question (`q`) et son pas.

    Les tables comptent les faits DISTINCTS (sujet, relation, objet) : MuSiQue compose plusieurs questions sur la même chaîne, et un même fait
    revient (« Literature of East Germany >> country » quatre fois dans le dev) ; le verdict retenu est celui de la première occurrence, les
    suivantes sont écrites dans `faits` avec `doublon: true` et comptées dans `occurrences`. Les sous-questions libres, de même, par (texte,
    réponse)."""
    banc = banc or BancMusique(base)
    total: Counter = Counter()
    par_famille: dict[str, Counter] = defaultdict(Counter)
    par_relation: dict[str, Counter] = defaultdict(Counter)
    exemples: dict[str, dict[str, list]] = defaultdict(lambda: defaultdict(list))
    total_libres: Counter = Counter()
    exemples_libres: dict[str, list] = defaultdict(list)
    occurrences: Counter = Counter()
    vus: set = set()
    for rang_q, q in enumerate(questions):
        q2 = au_format_2wiki(q)
        for sq in sous_questions(q):
            if sq["triplet"] is None:
                cle = ("libre", sq["texte"], sq["reponse"])
                occurrences["libres"] += 1
                if cle in vus:
                    continue
                vus.add(cle)
                v = banc.verdict_libre(q2, sq)
                total_libres[v["verdict"]] += 1
                if libres is not None:
                    libres.append({"q": rang_q, "id": q.get("id"), "pas": sq["pas"], **v})
                if len(exemples_libres[v["verdict"]]) < exemples_max:
                    exemples_libres[v["verdict"]].append(v)
                continue
            occurrences["faits"] += 1
            if sq["triplet"] in vus:
                if faits is not None:
                    faits.append({"q": rang_q, "id": q.get("id"), "pas": sq["pas"], "doublon": True, "sujet": sq["triplet"][0],
                                  "relation": sq["triplet"][1], "objet": sq["triplet"][2]})
                continue
            vus.add(sq["triplet"])
            v = banc.verdict(q2, sq)
            relation = v["relation"]
            for compteur in (total, par_famille[v["famille"]], par_relation[relation]):
                compteur["total"] += 1
                compteur[v["verdict"]] += 1
                if v.get("strict"):
                    compteur[v["strict"]] += 1
            if faits is not None:
                faits.append({"q": rang_q, "id": q.get("id"), "pas": sq["pas"], **v})
            if len(exemples[relation][v["verdict"]]) < exemples_max:
                exemples[relation][v["verdict"]].append({k: v.get(k) for k in ("sujet", "objet", "titre_support", "phrase", "base", "sous_cause",
                                                                                 "strict")})
    cles = ("total",) + VERDICTS + ("juste et lu", "juste ambigu", "juste non lu")
    return {
        "questions": len(questions), "faits": total["total"], "occurrences": dict(occurrences),
        "verdicts": {k: total.get(k, 0) for k in cles},
        "par_famille": {f: {k: c.get(k, 0) for k in cles} for f, c in par_famille.items()},
        "par_relation": {r: {"famille": FAMILLE_2WIKI if r in RELATIONS_TAKALAYA else FAMILLE_AUTRES, **{k: c.get(k, 0) for k in cles}}
                         for r, c in sorted(par_relation.items(), key=lambda kv: -kv[1]["total"])},
        "exemples": {r: dict(e) for r, e in exemples.items()},
        "libres": {"total": sum(total_libres.values()), "verdicts": dict(total_libres.most_common()),
                   "exemples": {k: [{x: e[x] for x in ("texte", "reponse", "entites", "base")} for e in l] for k, l in exemples_libres.items()}},
    }


def comparer_a_2wiki(rapport: dict, faits_2wiki: Path) -> dict:
    """Les mêmes chiffres sur 2Wiki pour les relations communes : pour chaque relation de la table présente dans MuSiQue, écrit juste, écrit
    faux, juste et lu, rapportés aux faits « exigibles » (sans « absent des paragraphes » côté 2Wiki, sans « absent du paragraphe » côté
    MuSiQue — le dénominateur du verdict est le même : les faits que le texte donne à lire) ; des deux côtés, les faits distincts.

    Exemple (26 octobre 2026) : spouse, 2Wiki : 991 faits exigibles, écrit juste 93 %, juste et lu 76 % ; MuSiQue : 45 exigibles, 36 % et
    33 % → la chaîne tient moins bien hors de 2Wiki sur cette relation ; place of birth : 64 % / 57 % contre 69 % / 66 % → elle tient."""
    par_relation: dict[str, Counter] = defaultdict(Counter)
    with open(faits_2wiki, encoding="utf-8") as f:
        vus: set = set()
        for ligne in f:
            v = json.loads(ligne)
            cle = (v["sujet"], v["relation"], v["objet"])
            if cle in vus:
                continue      # les faits distincts, comme côté MuSiQue
            vus.add(cle)
            c = par_relation[v["relation"]]
            c["total"] += 1
            c[v["verdict"]] += 1
            if v.get("strict"):
                c[v["strict"]] += 1
    out: dict[str, dict] = {}
    for r, m in rapport["par_relation"].items():
        if m["famille"] != FAMILLE_2WIKI:
            continue
        w = par_relation.get(r, Counter())
        exig_w = w["total"] - w["absent des paragraphes"]
        exig_m = m["total"] - m["absent du paragraphe"]
        out[r] = {"2wiki_faits": w["total"], "2wiki_exigibles": exig_w,
                  "2wiki_juste": round(w["écrit juste"] / exig_w, 4) if exig_w else None,
                  "2wiki_faux": round(w["écrit faux"] / exig_w, 4) if exig_w else None,
                  "2wiki_juste_et_lu": round(w["juste et lu"] / exig_w, 4) if exig_w else None,
                  "musique_faits": m["total"], "musique_exigibles": exig_m,
                  "musique_juste": round(m["écrit juste"] / exig_m, 4) if exig_m else None,
                  "musique_faux": round(m["écrit faux"] / exig_m, 4) if exig_m else None,
                  "musique_juste_et_lu": round(m["juste et lu"] / exig_m, 4) if exig_m else None}
    tot_w = Counter()
    tot_m = Counter()
    for r, d in out.items():
        w = par_relation.get(r, Counter())
        tot_w.update({"exigibles": d["2wiki_exigibles"], "juste": w["écrit juste"], "faux": w["écrit faux"], "lu": w["juste et lu"]})
        m = rapport["par_relation"][r]
        tot_m.update({"exigibles": d["musique_exigibles"], "juste": m["écrit juste"], "faux": m["écrit faux"], "lu": m["juste et lu"]})
    # le total MuSiQue pondéré comme 2Wiki n'aurait pas de sens (les mélanges de relations diffèrent) : on donne aussi le total 2Wiki
    # repondéré par les effectifs de MuSiQue (chaque relation avec son taux 2Wiki, au poids de ses faits exigibles dans MuSiQue)
    poids = {r: d["musique_exigibles"] for r, d in out.items() if d["2wiki_exigibles"] and d["musique_exigibles"]}
    somme = sum(poids.values()) or 1
    repondere = {k: round(sum(out[r][f"2wiki_{k}"] * n for r, n in poids.items()) / somme, 4) for k in ("juste", "faux", "juste_et_lu")}
    return {"fichier_2wiki": str(faits_2wiki), "par_relation": out,
            "total_2wiki": {k: (round(tot_w[k] / tot_w["exigibles"], 4) if k != "exigibles" else tot_w[k]) for k in ("exigibles", "juste", "faux", "lu")},
            "total_musique": {k: (round(tot_m[k] / tot_m["exigibles"], 4) if k != "exigibles" else tot_m[k]) for k in ("exigibles", "juste", "faux", "lu")},
            "total_2wiki_au_melange_de_musique": repondere}


def au_format_du_banc_2wiki(rapport: dict) -> dict:
    """Les faits des relations de 2Wiki au format du rapport de `banc_extracteur.py` ({faits, taux, taux_strict, par_relation}), pour le
    journal (`tableau.py --banc`) : « non écrit » y compte aussi les sujets et objets non résolus (le banc de 2Wiki les classe en « non écrit »,
    sous-cause « le sujet n'est pas une notion »), « absent des paragraphes » est « absent du paragraphe ».
    Exemple : 640 faits, 375 écrit juste → taux « écrit juste » 0,586."""
    c = rapport["par_famille"].get(FAMILLE_2WIKI, {})
    n = c.get("total", 0)
    comptes = {"écrit juste": c.get("écrit juste", 0), "écrit faux": c.get("écrit faux", 0),
               "non écrit": c.get("non écrit", 0) + c.get("sujet non résolu", 0) + c.get("objet non résolu", 0),
               "absent des paragraphes": c.get("absent du paragraphe", 0)}
    return {"faits": n, "verdicts": comptes, "taux": {k: round(v / n, 4) if n else 0.0 for k, v in comptes.items()},
            "taux_strict": round(c.get("juste et lu", 0) / n, 4) if n else 0.0,
            "par_relation": {r: m for r, m in rapport["par_relation"].items() if m["famille"] == FAMILLE_2WIKI}}


def lisible(rapport: dict) -> str:
    """Le rapport en texte : les verdicts globaux et par famille, la table par relation, les sous-questions libres, la comparaison, les exemples."""
    def ligne(nom: str, c: dict) -> str:
        t = c["total"] or 1
        return f"{nom[:44]:<44} {c['total']:>5}  " + "  ".join(f"{c[k]:>4} {c[k] / t:>4.0%}" for k in VERDICTS) + \
            f"  {c['juste et lu']:>4} {c['juste et lu'] / t:>4.0%}"
    entete = f"{'':<44} {'total':>5}  " + "  ".join(f"{k[:9]:>9}" for k in VERDICTS) + f"  {'juste+lu':>9}"
    occ = rapport.get("occurrences", {})
    l = [f"base {rapport.get('base', '?')} · questions {rapport['questions']:,} · faits distincts (sous-questions à triplet) {rapport['faits']:,} "
         f"({occ.get('faits', 0):,} occurrences) · sous-questions libres distinctes {rapport['libres']['total']:,} ({occ.get('libres', 0):,})", "",
         entete, ligne("TOTAL", rapport["verdicts"])]
    for f, c in rapport["par_famille"].items():
        l.append(ligne(f, c))
    l += ["", "par relation :", entete]
    for r, c in rapport["par_relation"].items():
        l.append(ligne(("· " if c["famille"] == FAMILLE_2WIKI else "  ") + r, c))
    lib = rapport["libres"]
    l += ["", f"SOUS-QUESTIONS LIBRES (mesure faible : la réponse reliée directement à une entité nommée) : {lib['total']:,}"]
    for k, n in lib["verdicts"].items():
        l.append(f"  {n:>5} ({n / (lib['total'] or 1):.1%})  {k}")
        for e in lib["exemples"].get(k, [])[:3]:
            l.append(f"         {e['texte'][:90]} → {e['reponse']}  entités {e['entites']}  {e['base'][:100]}")
    comp = rapport.get("comparaison_2wiki")
    if comp:
        l += ["", f"COMPARAISON AVEC 2WIKI ({comp['fichier_2wiki']}), relations communes, taux sur les faits exigibles (objet écrit dans le texte) :",
              f"{'relation':<24} {'2Wiki exig.':>11} {'juste':>6} {'faux':>6} {'j+lu':>6}   {'MuSiQue exig.':>13} {'juste':>6} {'faux':>6} {'j+lu':>6}"]
        def pc(x):
            return f"{x:>6.0%}" if x is not None else f"{'—':>6}"
        for r, d in comp["par_relation"].items():
            l.append(f"{r:<24} {d['2wiki_exigibles']:>11,} {pc(d['2wiki_juste'])} {pc(d['2wiki_faux'])} {pc(d['2wiki_juste_et_lu'])}   "
                     f"{d['musique_exigibles']:>13,} {pc(d['musique_juste'])} {pc(d['musique_faux'])} {pc(d['musique_juste_et_lu'])}")
        tw, tm, rp = comp["total_2wiki"], comp["total_musique"], comp["total_2wiki_au_melange_de_musique"]
        l.append(f"{'TOTAL':<24} {tw['exigibles']:>11,} {pc(tw['juste'])} {pc(tw['faux'])} {pc(tw['lu'])}   "
                 f"{tm['exigibles']:>13,} {pc(tm['juste'])} {pc(tm['faux'])} {pc(tm['lu'])}")
        l.append(f"{'2Wiki au mélange MuSiQue':<24} {'':>11} {pc(rp['juste'])} {pc(rp['faux'])} {pc(rp['juste_et_lu'])}")
    l += ["", "EXEMPLES (trois par case) :"]
    for r, cases in rapport["exemples"].items():
        for verdict, ex in cases.items():
            l.append(f"── {r} : {verdict}")
            for e in ex:
                l.append(f"   {e['sujet']} → {e['objet']}  [{e['titre_support']}] {(e['phrase'] or '')[:160]}")
                if e.get("base"):
                    l.append(f"      base : {' ; '.join(e['base'])[:200]}")
    return "\n".join(l)


def lire_questions(chemin: Path, limite: int | None = None) -> list[dict]:
    """Les questions d'un fichier MuSiQue (JSONL, une question par ligne), les `limite` premières si donné."""
    out = []
    with open(chemin, encoding="utf-8") as f:
        for ligne in f:
            if ligne.strip():
                out.append(json.loads(ligne))
                if limite and len(out) >= limite:
                    break
    return out


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--base", type=Path, default=DONNEES / "takalaya" / "musique-dev.rkyv")
    p.add_argument("--jeu", type=Path, default=DONNEES / "jeux" / "musique" / "musique_ans_v1.0_dev.jsonl")
    p.add_argument("--sortie", type=Path, default=DONNEES / "mesures" / "banc_musique", help="sans extension : .json, .txt, .faits.jsonl, .libres.jsonl")
    p.add_argument("--comparer", type=Path, default=DONNEES / "mesures" / "banc_extracteur.homonymes.faits.jsonl",
                   help="les verdicts par fait du banc de 2Wiki (banc_extracteur.py --faits) ; « - » pour ne pas comparer")
    p.add_argument("--limite", type=int, default=None)
    args = p.parse_args(argv)
    import takalaya

    t0 = time.time()
    # `Archive.open` (second audit d'optimisation §1.6) : lecture seule, par mmap, sans copier la base en mémoire.
    base = takalaya.Archive.open(str(args.base))
    print(f"base chargée en {time.time() - t0:.1f} s : {base.notion_count():,} notions")
    questions = lire_questions(args.jeu, args.limite)
    t0 = time.time()
    faits: list = []
    libres: list = []
    rapport = mesurer(base, questions, faits=faits, libres=libres)
    rapport.update(base=str(args.base), jeu=str(args.jeu), duree_s=round(time.time() - t0))
    if str(args.comparer) != "-" and args.comparer.exists():
        rapport["comparaison_2wiki"] = comparer_a_2wiki(rapport, args.comparer)
    args.sortie.parent.mkdir(parents=True, exist_ok=True)
    for suffixe, lignes in ((".faits.jsonl", faits), (".libres.jsonl", libres)):
        with open(str(args.sortie) + suffixe, "w", encoding="utf-8") as f:
            for v in lignes:
                f.write(json.dumps(v, ensure_ascii=False) + "\n")
    Path(str(args.sortie) + ".json").write_text(json.dumps(rapport, indent=2, ensure_ascii=False), encoding="utf-8")
    Path(str(args.sortie) + ".famille2wiki.json").write_text(json.dumps(au_format_du_banc_2wiki(rapport), indent=2, ensure_ascii=False),
                                                              encoding="utf-8")
    texte = lisible(rapport)
    Path(str(args.sortie) + ".txt").write_text(texte, encoding="utf-8")
    print(texte[:9000])
    print(f"\n→ {args.sortie}.json / .txt / .faits.jsonl / .libres.jsonl ({rapport['duree_s']} s)")


if __name__ == "__main__":
    main()
