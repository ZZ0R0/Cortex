#!/usr/bin/env python3
"""Phase 5 — répondre à une question sans aucun modèle de langage : la référence que tout intellect devra battre.

    .venv/bin/python poc/intellect/sans_modele.py --base poc/data/takalaya/simple.rkyv "Who can build the dam?"
    .venv/bin/python poc/intellect/sans_modele.py --base … --jeu poc/data/jeux/genere/simple.jsonl      # le score

À quoi ça sert : la couche de lecture EST l'extracteur (ROADMAP.md) : la question passe par le même spaCy et la même extraction
que le corpus, ce qui donne directement une requête takalaya ; la réponse est rendue par `render`. Aucun poids appris : si ça
répond juste, c'est la base et la requête ; si ça répond faux, on voit exactement où (la requête et les composés trouvés).

Ce qu'il fait, pour « Who can build the dam? » :
1. analyse la question comme une phrase du corpus → les triplets `(dam, patient, build)` ; le mot interrogatif n'est pas une notion,
   donc le rôle qu'il tenait manque : c'est le **trou** ; le mot interrogatif dit quel rôle on attend (who → agent, what → patient,
   where → lieu, when → temps) ;
2. la requête : les composés qui ont la tête `build` et la partie `patient: dam`, sans négation — `matching(build, [(patient, dam)],
   interdits=[(polarité, non)])` : la subsomption de takalaya ;
3. parmi les composés trouvés, la partie au rôle attendu la plus comptée gagne (le vote de la nuit, D50) ; s'il n'y a rien, on
   élargit : chaque partie connue est remplacée par sa notion la plus proche (`closests`), comme le pas latéral de `fill` ;
4. rend la réponse (`name`), le rôle, les composés qui la portent (`render`, avec leurs comptes) : le chemin est la justification.

Sur un jeu (`--jeu`, un .jsonl de `generer.py` ou le dev de 2Wiki), il mesure la part de réponses exactes (*exact match*, insensible
à la casse) et écrit le détail dans `<jeu>.reponses.jsonl`.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE_POC))

from cortex.analyse import analyser  # noqa: E402
from cortex.comptage import forme_utile  # noqa: E402
from cortex.extraction import ROLES_PREPOSITION, index_groupes, triplets  # noqa: E402
from cortex.transition_v3 import premiers_proches  # noqa: E402
from ingestion.entites import fusionner_groupes_contigus, fusionner_noms_propres  # noqa: E402

ROLE_DU_MOT = {"who": "agent", "whom": "beneficiaire", "what": "patient", "where": "lieu", "when": "moment"}
AUXILIAIRES = {"can", "do", "will", "could", "would", "may", "must", "should"}


def groupes_de_la_base(base) -> set[str]:
    """Les notions composées de plusieurs mots (« united states », « black hole ») : ce que l'ingestion a fusionné, pour que la
    question soit fusionnée pareil. Lues en parcourant les noms des notions de la base, dans la langue des textes seulement (pas les
    titres de la langue « doc »)."""
    return {nom for nom in (base.name_in(i, base.text_lang()) for i in range(1, base.allocated())) if nom and " " in nom}


class Repondeur:
    def __init__(self, base) -> None:
        self.base = base
        self.non = base.vocabulary_id("non")
        self.polarite = base.vocabulary_id("polarité")
        self.verbe = base.vocabulary_id("verbe")
        self.groupes, self.index = index_groupes(groupes_de_la_base(base))

    def requete(self, question: str) -> dict | None:
        """La question → (verbe, parties connues, rôle attendu). Rien si la question n'a pas de verbe connu.

        Exemple : « Who can build the dam? » → verbe `build`, parties `{patient: dam}`, rôle attendu `agent`.
        Ce qu'elle fait : analyse ; triplets dont le gouverneur est un verbe de la base ; le verbe le plus porteur de parties ;
        le rôle attendu d'après le premier mot interrogatif (défaut : agent si absent des parties, sinon patient).
        """
        mots = next(iter(analyser([question])), [])
        if not mots:
            return None
        mots = fusionner_noms_propres(mots)
        if self.groupes:
            mots = fusionner_groupes_contigus(mots, self.groupes, self.index["lg_max"])
        interrogatif = next((m.base for m in mots if m.base in ROLE_DU_MOT), None)
        # les positions qui peuvent porter le verbe : les mots étiquetés VERB, la racine de la phrase (dans une question, spaCy
        # étiquette souvent le verbe comme un nom : « What does the aircraft use? » → use NOUN ROOT), et le mot qui suit un auxiliaire
        positions_verbe = {i for i, m in enumerate(mots) if m.categorie == "VERB" or (m.gouverneur < 0 and m.est_notion())}
        for i, m in enumerate(mots[:-1]):
            if m.categorie == "AUX" and m.base in AUXILIAIRES and mots[i + 1].est_notion():
                positions_verbe.add(i + 1)
        par_verbe: dict[int, list[tuple[str, str]]] = {i: [] for i in positions_verbe if self.base.id(mots[i].base) is not None}
        for t in triplets(mots):
            if t.position in par_verbe and forme_utile(t.source):
                par_verbe[t.position].append((t.role, t.source))
        if not par_verbe:
            return None
        position, parts = max(par_verbe.items(), key=lambda vp: (len(vp[1]), -vp[0]))
        verbe = mots[position].base
        # une préposition restée sans complément, rattachée au verbe (« come from ? », « lose to ? ») dit le rôle qui manque
        enfants = {m.gouverneur for m in mots}
        prep_trainante = next((m.base for i, m in enumerate(mots) if m.categorie == "ADP" and m.gouverneur == position
                               and m.relation in ("prep", "agent") and i not in enfants), None)
        parties = {}
        for role, mot in parts:
            if self.base.id(mot) is not None and role not in parties:
                parties[role] = mot
        attendu = None
        if prep_trainante == "by":
            attendu = "agent"
        elif prep_trainante:
            attendu = ROLES_PREPOSITION.get(prep_trainante)
        if attendu is None:
            attendu = ROLE_DU_MOT.get(interrogatif or "", None)
        if attendu is None or attendu in parties:
            attendu = "agent" if "agent" not in parties else "patient"
        return {"verbe": verbe, "parties": parties, "attendu": attendu, "interrogatif": interrogatif}

    def lectures(self, question: str, maximum: int = 4) -> list[dict]:
        """Les k lectures possibles d'une question, la plus probable d'abord — ce que la politique (§2.4) choisira.

        Une lecture = un verbe (une position de la phrase), ses parties connues, un rôle attendu. Les variations : chaque position qui
        peut porter le verbe (VERB, racine, mot après un auxiliaire), les groupes nominaux fusionnés ou non, et, à défaut du rôle dit par
        la question, l'autre rôle manquant. Mesuré sur 1 500 questions générées : 4,9 % des questions où la première lecture échoue
        ont la bonne réponse parmi les candidats d'une autre lecture.
        Exemple : « What does the city copy? » (spaCy lit « city copy » comme un nom composé) → lecture 1 : verbe `copy` (racine),
        parties {composant: city} ; lecture 2 : les mêmes sans fusion ; … ; la lecture juste a `copy` pour verbe et `city` pour agent.
        """
        brut = next(iter(analyser([question])), [])
        if not brut:
            return []
        lectures: list[dict] = []
        vues: set[tuple] = set()
        for fusion in (True, False):
            mots = fusionner_noms_propres(brut)
            if fusion and self.groupes:
                mots = fusionner_groupes_contigus(mots, self.groupes, self.index["lg_max"])
            interrogatif = next((m.base for m in mots if m.base in ROLE_DU_MOT), None)
            positions = {i for i, m in enumerate(mots) if m.categorie == "VERB" or (m.gouverneur < 0 and m.est_notion())}
            for i, m in enumerate(mots[:-1]):
                if m.categorie == "AUX" and m.base in AUXILIAIRES and mots[i + 1].est_notion():
                    positions.add(i + 1)
            trip = triplets(mots)
            enfants = {m.gouverneur for m in mots}
            for position in sorted(positions, key=lambda p: -sum(1 for t in trip if t.position == p)):
                verbe = mots[position].base
                if self.base.id(verbe) is None:
                    continue
                parties: dict[str, str] = {}
                for t in trip:
                    if t.position == position and forme_utile(t.source) and self.base.id(t.source) is not None and t.role not in parties:
                        parties[t.role] = t.source
                prep = next((m.base for k, m in enumerate(mots) if m.categorie == "ADP" and m.gouverneur == position
                             and m.relation in ("prep", "agent") and k not in enfants), None)
                attendus: list[str] = []
                if prep == "by":
                    attendus.append("agent")
                elif prep and ROLES_PREPOSITION.get(prep):
                    attendus.append(ROLES_PREPOSITION[prep])
                if interrogatif and ROLE_DU_MOT.get(interrogatif):
                    attendus.append(ROLE_DU_MOT[interrogatif])
                for role in ("agent", "patient", "lieu"):
                    if role not in attendus:
                        attendus.append(role)
                for attendu in [a for a in attendus if a not in parties][:2]:
                    cle = (verbe, tuple(sorted(parties.items())), attendu)
                    if cle in vues:
                        continue
                    vues.add(cle)
                    lectures.append({"verbe": verbe, "parties": dict(parties), "attendu": attendu, "interrogatif": interrogatif, "fusion": fusion})
        return lectures[:maximum]

    def composes(self, verbe_id: int, parties_ids: list[tuple[int, int]]) -> list[int]:
        return self.base.matching(verbe_id, parties_ids, [(self.polarite, self.non)], [])

    def repondre(self, question: str) -> dict:
        """La réponse, son rôle, et les composés qui la portent.

        Exemple : « Who can build the dam? » sur une base où `build{agent: army, patient: dam}` a été lu 5 fois et
        `build{agent: beaver, patient: dam}` 1 fois → `{"reponse": "army", "votes": {"army": 5, "beaver": 1}, "chemin": ["build{agent: army,
        patient: dam} ×5", …]}`.
        """
        rq = self.requete(question)
        if rq is None:
            return {"question": question, "reponse": None, "raison": "aucun verbe connu dans la question"}
        base = self.base
        verbe_id = base.id(rq["verbe"])
        role_ids = {r: base.vocabulary_id(r) for r in set(rq["parties"]) | {rq["attendu"]}}
        parties_ids = [(role_ids[r], base.id(m)) for r, m in rq["parties"].items() if role_ids[r] is not None]
        attendu_id = role_ids[rq["attendu"]]
        trouves = self.composes(verbe_id, parties_ids) if attendu_id is not None else []
        elargi = False
        if not trouves and parties_ids:
            # le pas latéral : une partie remplacée par sa plus proche voisine
            elargi = True
            for i, (role_id, part_id) in enumerate(parties_ids):
                for proche, _ in premiers_proches(base, part_id, 5):
                    essai = list(parties_ids)
                    essai[i] = (role_id, proche)
                    trouves = self.composes(verbe_id, essai)
                    if trouves:
                        break
                if trouves:
                    break
        votes: Counter[int] = Counter()
        for e in trouves:
            part = base.part(e, attendu_id) if attendu_id is not None else None
            if part is not None and not base.is_compound(part):
                votes[part] += base.compound_count(e) or 1
        if not votes:
            return {"question": question, "reponse": None, "requete": rq, "composes": len(trouves),
                    "raison": "aucun composé ne répond" if not trouves else "les composés trouvés n'ont pas le rôle attendu"}
        meilleur, _ = votes.most_common(1)[0]
        chemin = [f"{base.render(e)} ×{base.compound_count(e)}" for e in trouves if base.part(e, attendu_id) == meilleur][:5]
        return {"question": question, "reponse": base.name(meilleur), "role": rq["attendu"], "requete": rq, "elargi": elargi,
                "votes": {base.name(p): n for p, n in votes.most_common(5)}, "chemin": chemin}


def normaliser(texte: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", "", (texte or "").lower())).strip()


def evaluer(repondeur: Repondeur, questions: list[dict], champ_question: str, champ_reponse: str) -> dict:
    """Le score exact match sur un jeu, et le détail par question."""
    details = []
    justes = 0
    for q in questions:
        r = repondeur.repondre(q[champ_question])
        attendu = q[champ_reponse]
        attendus = attendu if isinstance(attendu, list) else [attendu]
        juste = r.get("reponse") is not None and normaliser(r["reponse"]) in {normaliser(a) for a in attendus}
        justes += juste
        details.append({"question": q[champ_question], "attendu": attendu, "obtenu": r.get("reponse"), "juste": juste,
                        "raison": r.get("raison"), "elargi": r.get("elargi"), "chemin": r.get("chemin")})
    return {"questions": len(questions), "justes": justes, "exact_match": round(justes / len(questions), 4) if questions else 0.0,
            "sans_reponse": sum(1 for d in details if d["obtenu"] is None), "details": details}


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("question", nargs="?")
    p.add_argument("--base", type=Path, required=True)
    p.add_argument("--jeu", type=Path, default=None, help="un .jsonl de generer.py, ou le dev.json de 2Wiki")
    p.add_argument("--limite", type=int, default=None)
    args = p.parse_args(argv)
    import takalaya

    # `Archive.open` (second audit d'optimisation §1.6) : lecture seule, par mmap, sans copier la base en mémoire.
    base = takalaya.Archive.open(str(args.base))
    rep = Repondeur(base)
    if args.question:
        print(json.dumps(rep.repondre(args.question), ensure_ascii=False, indent=2))
        return
    if args.jeu is None:
        p.error("une question ou --jeu")
    t0 = time.time()
    if args.jeu.suffix == ".jsonl":
        questions = [json.loads(l) for l in open(args.jeu, encoding="utf-8") if l.strip()]
        champs = ("question", "reponse")
    else:
        questions = json.load(open(args.jeu, encoding="utf-8"))
        champs = ("question", "answer")
    if args.limite:
        questions = questions[: args.limite]
    resultat = evaluer(rep, questions, *champs)
    sortie = Path(str(args.jeu) + ".reponses.jsonl")
    with open(sortie, "w", encoding="utf-8") as f:
        for d in resultat["details"]:
            f.write(json.dumps(d, ensure_ascii=False) + "\n")
    print(f"{resultat['questions']:,} questions · exact match {resultat['exact_match']:.1%} ({resultat['justes']:,}) · "
          f"sans réponse {resultat['sans_reponse']:,} · {time.time() - t0:.0f} s → {sortie}")
    raisons = Counter(d["raison"] for d in resultat["details"] if not d["juste"])
    for raison, n in raisons.most_common():
        print(f"  {n:>7,}  {raison or 'réponse fausse'}")


if __name__ == "__main__":
    main()
