#!/usr/bin/env python3
"""La proposition « ancres » (PLAN-INTELLECT §2.3), sans modèle : répondre par les chemins courts entre les entités de la question.

    .venv/bin/python poc/intellect/ancres.py --base poc/data/takalaya/2wiki-contextes.rkyv "Who is the mother of the director of film Polish-Russian War (Film)?"
    .venv/bin/python poc/intellect/ancres.py --base … --jeu poc/data/jeux/2wiki/dev.json --limite 2000

À quoi ça sert : tester la troisième façon de demander (l'idée de l'utilisateur) : le modèle n'écrit pas de requête, il donne les
**ancres** (les notions clés de la question), takalaya construit le sous-graphe qui les relie, et un classement des chemins donne la
réponse. Ici, sans modèle : les ancres sont les groupes nominaux et noms propres de la question ; le classement est le score
harmonique (le `series` de `walk.rs`), propagé depuis chaque ancre.

Ce qu'il fait, pour « Who is the mother of the director of film Polish-Russian War? » :
1. **les ancres** : la question analysée par spaCy ; les groupes nominaux connus de la base fusionnés (« polish-russian war ») ; les
   mots porteurs qui sont des notions de la base deviennent des ancres, sauf les mots de relation (mother, director, film…), qui
   disent ce qu'on cherche mais ne sont pas des entités ;
2. **le sous-graphe** : depuis chaque ancre, `--sauts` pas, par les liens de profil dans les deux sens (`links_lmi`, `sources_all`) et
   à travers les événements (`occurrences_all` : une ancre partie d'un événement atteint ses autres parties et sa tête) ; chaque nœud
   atteint reçoit le score harmonique du meilleur chemin, et le **nombre d'ancres** qui l'atteignent ;
3. **le classement** : les candidats sont les notions atteintes qui ne sont ni une ancre ni un mot de la question ni un mot de
   relation ; d'abord celles atteintes par le plus d'ancres, puis — si la question commence par « who » ou « which » — les notions de
   plusieurs mots (un nom de personne, de film, de lieu) devant les mots simples, puis le score ;
4. rend le meilleur candidat, les ancres, et les cinq premiers candidats (la justification lisible).

Sur un jeu (`--jeu`, le dev de 2Wiki), la part de réponses exactes, par type de question, et le détail dans `<jeu>.ancres.jsonl`.
C'est une **borne basse** de la proposition : sans modèle, personne ne choisit les ancres ni ne lit la question ; un intellect
entraîné ferait les deux.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE_POC))

from cortex.analyse import analyser  # noqa: E402
from cortex.extraction import index_groupes  # noqa: E402
from cortex.transition_v3 import premieres_sources  # noqa: E402
from ingestion.entites import fusionner_groupes_contigus, fusionner_noms_propres  # noqa: E402
from intellect.sans_modele import groupes_de_la_base, normaliser  # noqa: E402

# les mots de relation : ils disent ce qu'on cherche, ils ne sont pas des entités
MOTS_RELATION = {"film", "movie", "director", "mother", "father", "spouse", "wife", "husband", "country", "place", "date", "birth",
                 "death", "year", "person", "people", "name", "nationality", "city", "composer", "performer", "work", "born", "die",
                 "citizenship", "origin", "child", "sibling", "brother", "sister", "son", "daughter", "grandfather", "grandmother",
                 "paternal", "maternal", "same", "more", "first", "later", "earlier", "which", "what", "who", "when", "where", "come",
                 "release", "publish", "write", "direct", "have", "be", "do", "live", "early", "old", "young", "whose"}


class RepondeurAncres:
    def __init__(self, base, sauts: int = 2, largeur: int = 40) -> None:
        self.base = base
        self.sauts = sauts
        self.largeur = largeur
        self.groupes, self.index = index_groupes(groupes_de_la_base(base))
        self.voisins_cache: dict[int, list[tuple[int, float]]] = {}

    def ancres(self, question: str) -> tuple[list[int], set[str]]:
        """Les ancres d'une question, et tous ses mots porteurs (à exclure des réponses).

        Exemple : « Who is the mother of the director of film Polish-Russian War (Film)? » → ancres `[polish-russian war]` (si le groupe
        est une notion) ; mots : {mother, director, film, polish-russian war, polish-russian, war}.
        """
        mots = fusionner_noms_propres(next(iter(analyser([question])), []))
        if self.groupes:
            mots = fusionner_groupes_contigus(mots, self.groupes, self.index["lg_max"])
        ancres: list[int] = []
        tous: set[str] = set()
        for m in mots:
            if not m.est_notion():
                continue
            tous.add(m.base)
            tous.update(m.base.split())
            if m.base in MOTS_RELATION:
                continue
            node_id = self.base.id(m.base)
            if node_id is not None and node_id not in ancres:
                ancres.append(node_id)
        return ancres, tous

    def voisins(self, node_id: int) -> list[tuple[int, float]]:
        """Les voisins pondérés d'un nœud : cibles (LMI, sinon compte) et sources du profil, et les parties et têtes des événements
        où il est partie. Les `largeur` plus forts."""
        v = self.voisins_cache.get(node_id)
        if v is None:
            poids: dict[int, float] = {}
            for cible, lmi in self.base.links_lmi(node_id)[: self.largeur]:
                poids[cible] = max(poids.get(cible, 0.0), float(lmi))
            for cible, n in self.base.links_all(node_id)[: self.largeur]:
                poids.setdefault(cible, float(n))
            for source, n in premieres_sources(self.base, node_id, self.largeur):
                poids[source] = max(poids.get(source, 0.0), float(n))
            for e in self.base.occurrences_all(node_id)[: self.largeur]:
                compte = float(self.base.compound_count(e) or 1)
                for _, part in self.base.parts(e):
                    if part != node_id and not self.base.is_compound(part):
                        poids[part] = max(poids.get(part, 0.0), compte)
                tete = self.base.head(e)
                if tete is not None and tete != node_id:
                    poids[tete] = max(poids.get(tete, 0.0), compte)
            v = sorted(poids.items(), key=lambda kv: -kv[1])[: self.largeur]
            self.voisins_cache[node_id] = v
        return v

    def propager(self, ancre: int) -> dict[int, float]:
        """Le score harmonique du meilleur chemin depuis une ancre vers chaque nœud atteint en `sauts` pas (série : 1/(1/a + 1/w))."""
        scores: dict[int, float] = {ancre: float("inf")}
        frontiere = [ancre]
        for _ in range(self.sauts):
            suivante = []
            for n in frontiere:
                for v, w in self.voisins(n):
                    s = w if scores[n] == float("inf") else 1.0 / (1.0 / scores[n] + 1.0 / max(w, 1e-9))
                    if s > scores.get(v, 0.0):
                        if v not in scores:
                            suivante.append(v)
                        scores[v] = s
            frontiere = suivante
        return scores

    def repondre(self, question: str) -> dict:
        ancres, mots_question = self.ancres(question)
        if not ancres:
            return {"question": question, "reponse": None, "raison": "aucune ancre connue"}
        atteints: dict[int, list[float]] = {}
        for a in ancres:
            for n, s in self.propager(a).items():
                if n in ancres or self.base.is_compound(n):
                    continue
                atteints.setdefault(n, []).append(s)
        premier_mot = question.strip().lower().split()[0] if question.strip() else ""
        veut_un_nom = premier_mot in ("who", "which", "whose")
        candidats = []
        for n, scores in atteints.items():
            nom = self.base.name(n)
            if not nom or nom in mots_question or nom in MOTS_RELATION:
                continue
            compose = " " in nom
            candidats.append((len(scores), 1 if (compose == veut_un_nom) else 0, sum(scores), n, nom))
        if not candidats:
            return {"question": question, "reponse": None, "raison": "rien d'atteint", "ancres": [self.base.name(a) for a in ancres]}
        candidats.sort(reverse=True)
        n_ancres, _, score, meilleur, nom = candidats[0]
        return {"question": question, "reponse": nom, "ancres": [self.base.name(a) for a in ancres], "atteint_par": n_ancres,
                "score": round(score, 2), "candidats": [c[4] for c in candidats[:5]]}


def evaluer(rep: RepondeurAncres, questions: list[dict]) -> dict:
    details, justes = [], 0
    for q in questions:
        r = rep.repondre(q["question"])
        attendu = q["answer"]
        juste = r.get("reponse") is not None and normaliser(r["reponse"]) == normaliser(attendu)
        # « żuławski » pour « Xawery Żuławski » : un mot de la réponse attendue, compté à part comme partiel
        partiel = (not juste) and r.get("reponse") is not None and normaliser(r["reponse"]) in normaliser(attendu).split()
        justes += juste
        details.append({"question": q["question"], "type": q.get("type"), "attendu": attendu, "obtenu": r.get("reponse"), "juste": juste,
                        "partiel": partiel, "ancres": r.get("ancres"), "candidats": r.get("candidats"), "raison": r.get("raison")})
    par_type: dict[str, Counter] = {}
    for d in details:
        c = par_type.setdefault(d["type"] or "?", Counter())
        c["total"] += 1
        c["justes"] += d["juste"]
        c["partiels"] += d["partiel"]
    return {"questions": len(questions), "justes": justes, "exact_match": round(justes / len(questions), 4) if questions else 0.0,
            "partiels": sum(1 for d in details if d["partiel"]), "sans_reponse": sum(1 for d in details if d["obtenu"] is None),
            "par_type": {t: dict(c) for t, c in par_type.items()}, "details": details}


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("question", nargs="?")
    p.add_argument("--base", type=Path, required=True)
    p.add_argument("--jeu", type=Path, default=None)
    p.add_argument("--limite", type=int, default=None)
    p.add_argument("--sauts", type=int, default=2)
    p.add_argument("--largeur", type=int, default=40)
    args = p.parse_args(argv)
    import takalaya

    # `Archive.open` (second audit d'optimisation §1.6) : lecture seule, par mmap, sans copier la base en mémoire.
    base = takalaya.Archive.open(str(args.base))
    rep = RepondeurAncres(base, args.sauts, args.largeur)
    if args.question:
        print(json.dumps(rep.repondre(args.question), ensure_ascii=False, indent=2))
        return
    if args.jeu is None:
        p.error("une question ou --jeu")
    t0 = time.time()
    questions = json.load(open(args.jeu, encoding="utf-8"))
    if args.limite:
        questions = questions[: args.limite]
    res = evaluer(rep, questions)
    sortie = Path(str(args.jeu) + f".ancres.{args.base.stem}.jsonl")
    with open(sortie, "w", encoding="utf-8") as f:
        for d in res["details"]:
            f.write(json.dumps(d, ensure_ascii=False) + "\n")
    print(f"{res['questions']:,} questions · exact match {res['exact_match']:.1%} ({res['justes']:,}) · partiels {res['partiels']:,} · "
          f"sans réponse {res['sans_reponse']:,} · {time.time() - t0:.0f} s → {sortie}")
    for t, c in res["par_type"].items():
        print(f"  {t:<20} {c['justes']:>5} / {c['total']:<6} exacts  ({c['partiels']} partiels)")


if __name__ == "__main__":
    main()
