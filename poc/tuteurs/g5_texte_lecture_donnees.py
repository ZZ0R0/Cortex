"""Les données du groupe G5 (texte, lecture et cohérence des faits) : les valeurs que la base a pour chaque fait de preuve de 2Wiki.

    cd poc && ../.venv/bin/python -m tuteurs.g5_texte_lecture_donnees --processus 2

À quoi ça sert : les tuteurs de cohérence (PLAN-TUTEUR §3, cas 14 à 18 et 24) rangent les valeurs qu'un lecteur trouverait dans la base pour
un sujet et une relation — par exemple, pour (« Cleopatra IV », father), les deux pères que la base a écrits. Le banc d'ingestion
(`mesures/banc_extracteur.py`) calcule cette liste fait par fait mais n'en garde que le verdict ; ce module la garde entière, avec pour
chaque valeur son compte, si elle est la bonne (comparée à l'objet de la preuve par les règles du banc), l'événement qui la porte et les
articles d'où vient cet événement (`provenance`).
Exemple de ligne écrite : {"q": 9, "f": 1, "sujet": "Cleopatra IV", "relation": "father", "objet": "Ptolemy IX Lathyros", "verdict":
"écrit faux", "sujets": [3118], "valeurs": [{"id": 3150, "nom": "antiochus ix cyzicenus", "compte": 1, "juste": "", "strict": true,
"provenance": [3132], …}]}.
Ce qu'il fait : rejoue la première moitié de `Banc.verdict` (résolution du sujet et de l'objet, extension aux alias, faits du rôle,
précision de chaque valeur) sans chercher la phrase ; le verdict est repris du fichier du banc canonique (`banc_extracteur.canonique8`)
par (q, f). Lecture seule de la base, en mmap.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE_POC))

from mesures.banc_extracteur import (  # noqa: E402
    CHIFFRES, RELATIONS_TAKALAYA, VALEUR_DATE, Banc, date_de_preuve, objet_apparente, titres_apparentes, variantes_date,
)
from ingestion.entites import forme_du_titre  # noqa: E402

BASE = RACINE_POC / "data" / "takalaya" / "2wiki-contextes.rkyv"
JEU = RACINE_POC / "data" / "jeux" / "2wiki" / "dev.json"
BANC = RACINE_POC / "data" / "mesures" / "banc_extracteur.canonique8.faits.jsonl"
DOSSIER = RACINE_POC / "data" / "tuteurs" / "g5_texte_lecture"
SORTIE = DOSSIER / "valeurs_dev.jsonl"


def faits_avec_evenement(banc: Banc, sujets: set[int], relation: str) -> list[tuple[int, int | None, int, bool, int]]:
    """`Banc.faits_du_role`, avec l'id de l'événement qui porte chaque valeur (None pour un lien de profil).

    Exemple : (sujets de « Cleopatra IV », father) → [(id de antiochus ix cyzicenus, id de `parent{enfant: cleopatra iv, pere: antiochus ix
    cyzicenus}`, id de cleopatra iv, True, 1)].
    Ce qu'elle fait : la même lecture que le banc (liens de profil du rôle, puis événements dont le sujet est une partie du rôle sujet).
    """
    b = banc.base
    table = RELATIONS_TAKALAYA.get(relation)
    if table is None:
        return []
    stricts = table.get("stricts")
    tetes_strictes = {banc.tete(t) for t in table.get("tetes_strictes", ())} if "tetes_strictes" in table else None
    out = []
    for s in sujets:
        if b.is_compound(s):
            continue
        for role in table["liens"]:
            rid = banc.role_id.get(role)
            if rid is None:
                continue
            for cible, n in b.links(s, rid):
                if n > 0:
                    out.append((cible, None, s, stricts is None or role in stricts, n))
        if not table["evenements"]:
            continue
        tetes = {banc.tete(t): (rs, ro) for t, rs, ro in table["evenements"] if banc.tete(t) is not None}
        for ev in b.occurrences_all(s)[: banc.OCCURRENCES_MAX]:
            regles = tetes.get(b.head(ev))
            compte = b.compound_count(ev) or 0
            if regles is None or compte <= 0:
                continue
            roles_sujet, roles_objet = regles
            parties = [(banc.roles.get(r, ""), p) for r, p in b.parts(ev)]
            if not any(p == s and r in roles_sujet for r, p in parties):
                continue
            tete_stricte = tetes_strictes is None or b.head(ev) in tetes_strictes
            for r, p in parties:
                if p != s and r in roles_objet:
                    out.append((p, ev, s, tete_stricte and (stricts is None or r in stricts), compte))
    return out


def valeurs_du_fait(banc: Banc, question: dict, sujet: str, relation: str, objet: str) -> dict:
    """Les valeurs que la base a pour (sujet, relation), chacune jugée contre l'objet de la preuve.

    Exemple : (« Blind Shaft », director, « Li Yang ») → {"ids_sujet": [767], "sujets": [767], "objets": [3120], "valeurs": [{"id": 3120,
    "nom": "li yang", "compte": 2, "juste": "exact", "strict": True, "evenements": [{"id": …, "compte": 2, "provenance": [767]}]}]}.
    Ce qu'elle fait : la résolution et l'extension de `Banc.verdict` (mêmes règles, même ordre), puis, par valeur distincte, la somme des
    comptes, le drapeau « strict » (le rôle qui dit faux quand la valeur n'est pas la bonne), la précision (« exact », « graphie »,
    « imprécis » ou "") et les événements avec leur provenance (les articles qui les ont écrits).
    """
    b = banc.base
    titres_contexte = [t for t, _ in question.get("context", [])]
    preuves = [list(e) for e in question.get("evidences", [])]
    rang = preuves.index([sujet, relation, objet]) if [sujet, relation, objet] in preuves else len(preuves)
    intermediaire = any(e[2] == sujet for e in preuves[:rang])
    ids_s, _ = banc.resolveur.resoudre_dans_le_contexte(sujet, titres_contexte, question.get("question"), intermediaire)
    ids_o, _ = banc.resolveur.resoudre_dans_le_contexte(objet, titres_contexte, question.get("question"))
    ids_o = ids_o + [i for i in banc.resolveur.resoudre(objet)[0] if i not in ids_o]
    est_date = bool(RELATIONS_TAKALAYA.get(relation, {}).get("date")) or (variantes_date(objet) is not None and CHIFFRES.search(objet) is not None)
    ids_s_titres = [i for t in titres_apparentes(sujet, question) for i in banc.resolveur.resoudre(t)[0]]
    titres_o = [] if est_date else titres_apparentes(objet, question)
    ids_o_titres = [i for t in titres_o for i in banc.resolveur.resoudre(t)[0]]
    sujets = banc.etendre(ids_s + ids_s_titres, sujet)
    objets = banc.etendre(ids_o + ids_o_titres, None if est_date else objet)
    valeur_preuve = None
    if est_date:
        d = date_de_preuve(objet, annee_seule=True)
        valeur_preuve = d[2:].replace("-", "") if d else None

    def precision_de(cible: int) -> str:
        if cible in objets or (banc.etendre([cible]) & objets):
            return "exact"
        if not est_date and not b.is_compound(cible) and any(objet_apparente(o, b.name(cible) or "") for o in [objet] + titres_o):
            return "graphie"
        if valeur_preuve is not None:
            m = VALEUR_DATE.search(b.render(cible))
            if m:
                return banc.meme_date(m.group(1).zfill(8), valeur_preuve) or ""
        return ""

    valeurs: dict[int, dict] = {}
    for cible, ev, s, strict, compte in faits_avec_evenement(banc, sujets, relation):
        v = valeurs.get(cible)
        if v is None:
            v = valeurs[cible] = {"id": cible, "nom": b.name(cible) if not b.is_compound(cible) else b.render(cible), "compte": 0,
                                  "juste": precision_de(cible), "strict": False, "porteurs": [], "evenements": []}
        v["compte"] += max(1, compte)
        v["strict"] = v["strict"] or strict
        if s not in v["porteurs"]:
            v["porteurs"].append(s)
        if ev is not None and all(e["id"] != ev for e in v["evenements"]):
            v["evenements"].append({"id": ev, "compte": compte, "provenance": list(b.provenance(ev))[:8]})
    return {"ids_sujet": ids_s, "sujets": sorted(sujets), "objets": sorted(objets)[:50], "est_date": est_date,
            "valeurs": sorted(valeurs.values(), key=lambda v: (-v["compte"], v["id"]))}


_TRAVAIL: dict = {}


def _tranche(bornes: tuple[int, int]) -> list[dict]:
    banc, questions, verdicts = _TRAVAIL["banc"], _TRAVAIL["questions"], _TRAVAIL["verdicts"]
    sortie = []
    for q in range(*bornes):
        question = questions[q]
        for f, (sujet, relation, objet) in enumerate(question.get("evidences", [])):
            ligne = {"q": q, "f": f, "sujet": sujet, "relation": relation, "objet": objet, **verdicts.get((q, f), {})}
            if relation in RELATIONS_TAKALAYA:
                ligne.update(valeurs_du_fait(banc, question, sujet, relation, objet))
            sortie.append(ligne)
    return sortie


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--base", type=Path, default=BASE)
    p.add_argument("--jeu", type=Path, default=JEU)
    p.add_argument("--banc", type=Path, default=BANC)
    p.add_argument("--sortie", type=Path, default=SORTIE)
    p.add_argument("--processus", type=int, default=2)
    p.add_argument("--limite", type=int, default=None)
    args = p.parse_args(argv)
    import takalaya
    from cortex import execution
    base = takalaya.Archive.open(str(args.base))
    questions = json.loads(args.jeu.read_text(encoding="utf-8"))[: args.limite]
    verdicts = {}
    with open(args.banc, encoding="utf-8") as f:
        for ligne in f:
            v = json.loads(ligne)
            verdicts[(v["q"], v["f"])] = {k: v[k] for k in ("verdict", "strict", "precision") if k in v}
    banc = Banc(base)
    noms = {n for q in questions for e in q.get("evidences", []) for n in (e[0], e[2])}
    banc.resolveur.prechauffer(noms)
    _TRAVAIL.update(banc=banc, questions=questions, verdicts=verdicts)
    tranches = [(i, min(i + 200, len(questions))) for i in range(0, len(questions), 200)]
    args.sortie.parent.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    n = 0
    with open(args.sortie, "w", encoding="utf-8") as out:
        if args.processus <= 1:
            morceaux = map(_tranche, tranches)
            for m in morceaux:
                for ligne in m:
                    out.write(json.dumps(ligne, ensure_ascii=False) + "\n")
                    n += 1
        else:
            with execution.pool_fork(args.processus) as pool:
                for m in pool.imap(_tranche, tranches):
                    for ligne in m:
                        out.write(json.dumps(ligne, ensure_ascii=False) + "\n")
                        n += 1
    print(f"{n} faits en {time.time() - t0:.0f} s → {args.sortie}")


if __name__ == "__main__":
    main()
