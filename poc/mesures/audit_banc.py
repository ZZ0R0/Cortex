#!/usr/bin/env python3
"""L'audit du banc de l'extracteur : la vérité sur un échantillon lu à la main.

    .venv/bin/python poc/mesures/audit_banc.py preparer --faits <verdicts du banc, JSONL>     # tire l'échantillon, écrit les fiches à lire
    .venv/bin/python poc/mesures/audit_banc.py conclure --jugements poc/mesures/audit_banc.jugements.tsv

À quoi ça sert : le banc (`banc_extracteur.py`) aligne un fait de preuve avec une phrase par les noms. « Non écrit » y est donc une borne
haute des manques : la phrase « He moved to Brooklyn » contient l'objet « Brooklyn » d'un fait (X, place of birth, Brooklyn) sans dire que X y
est né. Ce module tire au sort 300 faits « non écrit », 100 « écrit faux » et 100 « écrit juste » (graine fixe 26), écrit pour chacun une
fiche (le fait, la phrase, ce que la base contient), et, une fois les fiches jugées par une lecture humaine (oui / non / partiel, une
justification d'une ligne), rend :
1. les taux corrigés : parmi les « non écrit », la part de vrais manques (la phrase exprime le fait) ; parmi les « écrit faux », la part de
   vraiment faux ; parmi les « écrit juste », la part de vraiment justes ;
2. le vrai rappel et la vraie précision par fait sur les 31 120, avec un intervalle à 95 % (bootstrap stratifié des fiches, `estimer`) ;
3. la répartition des vrais manques par étape de la chaîne (`tracer_fait.tracer` sur chaque « non écrit » jugé « oui ») et par relation, deux
   exemples réels par case.

Le jugement, défini : « oui » = la phrase (avec son paragraphe : un pronom qui renvoie au sujet compte) dit le fait tel que le jeu le pose ;
« partiel » = la phrase le dit à moitié ou par inférence (« born in Koyuk, a city … of the U.S. » pour un pays ; une nationalité déduite
d'« American-born ») ; « non » = la phrase cite l'objet sans dire le fait, ou dit autre chose. Pour « écrit juste » : « oui » = le fait écrit
dans la base est bien ce fait ; pour « écrit faux » : « oui » = la base a vraiment une autre valeur, fausse, et pas la bonne.

Ce qu'il écrit : `poc/data/mesures/audit_banc.fiches.jsonl` (preparer) ; `poc/data/mesures/audit_banc.jsonl` (un fait par ligne, avec le
jugement, la justification et, pour les vrais manques, le tracé), `audit_banc.json` et `audit_banc.txt` (conclure).
"""

from __future__ import annotations

import argparse
import json
import math
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE_POC))

from mesures.banc_extracteur import phrase_porteuse  # noqa: E402

DONNEES = RACINE_POC / "data"
FICHES = DONNEES / "mesures" / "audit_banc.fiches.jsonl"
SORTIE = DONNEES / "mesures" / "audit_banc"
JUGEMENTS = RACINE_POC / "mesures" / "audit_banc.jugements.tsv"   # versionné : la lecture humaine ne se refait pas
GRAINE = 26
TAILLES = {"non écrit": 300, "écrit faux": 100, "écrit juste": 100}
JUGEMENTS_POSSIBLES = ("oui", "non", "partiel")


def tirer(faits: list[dict], tailles: dict[str, int] = TAILLES, graine: int = GRAINE) -> list[dict]:
    """L'échantillon : pour chaque verdict, `tailles[verdict]` faits tirés sans remise avec la graine.

    Exemple : 31 120 verdicts dont 6 753 « non écrit » → 300 d'entre eux, toujours les mêmes pour la graine 26, plus 100 et 100.
    Ce qu'elle fait : un tirage par verdict, dans l'ordre des faits, avec un générateur par verdict (le tirage d'un verdict ne dépend pas de la
    taille des autres) ; chaque fait reçoit un identifiant lisible `nonecrit-007`.
    """
    sortie = []
    for verdict, n in tailles.items():
        groupe = [f for f in faits if f["verdict"] == verdict]
        for k, f in enumerate(random.Random(f"{graine}-{verdict}").sample(groupe, min(n, len(groupe)))):
            sortie.append({"id": f"{verdict.replace(' ', '').replace('é', 'e')}-{k:03d}", **f})
    return sortie


def fiche(fait: dict, question: dict) -> dict:
    """La fiche à lire : le fait, sa phrase (celle du banc, ou celle que l'alignement trouve pour un « écrit juste », que le banc ne cherche pas),
    et ce que la base contient."""
    titre, phrase, lecture = fait.get("titre", ""), fait.get("phrase", ""), fait.get("lecture", "")
    if not phrase:
        titre, phrase, lecture = phrase_porteuse(question, fait["sujet"], fait["objet"])
    return {"id": fait["id"], "verdict": fait["verdict"], "q": fait["q"], "f": fait["f"], "sujet": fait["sujet"], "relation": fait["relation"],
            "objet": fait["objet"], "titre": titre, "phrase": phrase, "lecture": lecture, "base": fait.get("base", []),
            "sous_cause": fait.get("sous_cause", ""), "precision": fait.get("precision", ""), "question": question.get("question", "")}


def lire_jugements(chemin: Path) -> dict[str, tuple[str, str]]:
    """Le fichier des jugements : une ligne `id<TAB>oui|non|partiel<TAB>justification` ; les lignes vides et `#` sont ignorées."""
    out: dict[str, tuple[str, str]] = {}
    for ligne in chemin.read_text(encoding="utf-8").splitlines():
        if not ligne.strip() or ligne.startswith("#"):
            continue
        ident, jugement, justification = (ligne.split("\t") + ["", ""])[:3]
        if jugement.strip() not in JUGEMENTS_POSSIBLES:
            raise ValueError(f"jugement inconnu pour {ident} : {jugement!r}")
        out[ident.strip()] = (jugement.strip(), justification.strip())
    return out


def wilson(k: float, n: int, z: float = 1.96) -> tuple[float, float]:
    """L'intervalle de Wilson à 95 % d'une proportion k/n. Exemple : 240/300 → (0,751, 0,842)."""
    if n == 0:
        return 0.0, 1.0
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    demi = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return max(0.0, centre - demi), min(1.0, centre + demi)


def etiquette(justification: str) -> str:
    """L'étiquette entre crochets en tête d'une justification (« [juste] la base a… » → "juste"), ou ""."""
    m = re.match(r"\s*\[(\w+)\]", justification)
    return m.group(1) if m else ""


def parts_de(lignes: list[dict]) -> dict[str, float]:
    """Pour un verdict du banc, la part de chaque vérité parmi les fiches lues : « juste », « faux », « manque », « hors ».

    Les règles (le jugement défini dans l'en-tête) : un « non écrit » oui = manque, partiel = ½ manque + ½ hors, non = hors ; un « écrit
    faux » oui = faux, partiel = ½ faux + ½ manque (un homonyme : la valeur d'un autre, celle du sujet absente), non [juste] = juste, non
    [manque] = manque, non [hors] = hors ; un « écrit juste » oui = juste, partiel = ½ juste + ½ faux (la valeur portée par un mot générique),
    non = faux.
    Exemple : 100 « écrit faux » dont 25 oui, 10 partiel, 17 [juste], 38 [manque], 10 [hors] → faux 0,30, manque 0,43, juste 0,17, hors 0,10.
    """
    n = len(lignes)
    out = {"juste": 0.0, "faux": 0.0, "manque": 0.0, "hors": 0.0}
    for li in lignes:
        j, e, v = li["jugement"], etiquette(li["justification"]), li["verdict"]
        if v == "non écrit":
            parts = {"oui": {"manque": 1}, "partiel": {"manque": .5, "hors": .5}, "non": {"hors": 1}}[j]
        elif v == "écrit faux":
            parts = {"oui": {"faux": 1}, "partiel": {"faux": .5, "manque": .5}}.get(j) or {e if e in out else "hors": 1}
        else:
            parts = {"oui": {"juste": 1}, "partiel": {"juste": .5, "faux": .5}, "non": {"faux": 1}}[j]
        for k, x in parts.items():
            out[k] += x / n
    return out


def estimer(totaux: dict[str, int], lignes: list[dict], tirages: int = 2000, graine: int = GRAINE) -> dict:
    """Le vrai rappel et la vraie précision par fait, à partir des comptes du banc et des fiches lues, avec un intervalle à 95 %.

    Définitions : J (vrais justes) = Σ sur les trois verdicts lus de (compte du banc × part « juste ») ; F (vrais faux), M (vrais manques)
    de même ; la part « hors » (la phrase ne dit pas le fait, ou la preuve du jeu contredit le texte) sort du dénominateur, comme les « absent
    des paragraphes ». Rappel = J / (J + F + M) : la part des faits que les paragraphes disent et que la base a juste. Précision = J / (J + F) :
    parmi les faits que la base écrit pour ce sujet et ce rôle, la part de justes.
    Exemple : juste 22 616 (parts 0,99 / 0,01), faux 1 211 (0,17 juste, 0,30 faux, 0,43 manque), non écrit 6 753 (0,70 manque) → J = 22 596,
    F = 589, M = 5 248 → rappel 79,5 %, précision 97,5 %.
    Ce qu'elle fait : le calcul au point, puis `tirages` rééchantillonnages avec remise des fiches de chaque verdict (bootstrap stratifié) ;
    l'intervalle est celui des centiles 2,5 et 97,5.
    """
    par_verdict: dict[str, list[dict]] = defaultdict(list)
    for li in lignes:
        par_verdict[li["verdict"]].append(li)

    def calcul(parts: dict[str, dict[str, float]]) -> dict[str, float]:
        j = f = m = 0.0
        for v, p in parts.items():
            j += totaux.get(v, 0) * p["juste"]
            f += totaux.get(v, 0) * p["faux"]
            m += totaux.get(v, 0) * p["manque"]
        return {"J": j, "F": f, "M": m, "rappel": j / (j + f + m) if j + f + m else 0.0, "precision": j / (j + f) if j + f else 0.0}
    parts = {v: parts_de(ls) for v, ls in par_verdict.items()}
    point = calcul(parts)
    hasard = random.Random(graine)
    rappels, precisions = [], []
    for _ in range(tirages):
        tire = {v: parts_de([hasard.choice(ls) for _ in ls]) for v, ls in par_verdict.items()}
        r = calcul(tire)
        rappels.append(r["rappel"])
        precisions.append(r["precision"])
    rappels.sort()
    precisions.sort()
    bas, haut = int(0.025 * tirages), int(0.975 * tirages) - 1
    taux = {v: p["manque"] if v == "non écrit" else p["faux"] if v == "écrit faux" else p["juste"] for v, p in parts.items()}
    intervalles = {}
    for v, ls in par_verdict.items():
        k = taux[v] * len(ls)
        intervalles[v] = wilson(k, len(ls))
    return {"parts": parts, "taux": taux, "intervalles_taux": intervalles, "vrais_justes": round(point["J"]), "vrais_faux": round(point["F"]),
            "vrais_manques": round(point["M"]), "faits_exprimes": round(point["J"] + point["F"] + point["M"]),
            "rappel": point["rappel"], "rappel_intervalle": (rappels[bas], rappels[haut]),
            "precision": point["precision"], "precision_intervalle": (precisions[bas], precisions[haut])}


def conclure(fiches: list[dict], jugements: dict[str, tuple[str, str]], totaux: dict[str, int], questions: list[dict],
             base_canonique=None, rejoueur=None) -> tuple[list[dict], dict]:
    """Fusionne fiches et jugements, trace les vrais manques, rend (les lignes de `audit_banc.jsonl`, le rapport)."""
    from mesures.tracer_fait import Rejoueur, tracer
    rejoueur = rejoueur or Rejoueur()
    lignes: list[dict] = []
    comptes: dict[str, Counter] = defaultdict(Counter)
    for fi in fiches:
        if fi["id"] not in jugements:
            continue
        jugement, justification = jugements[fi["id"]]
        ligne = {**fi, "jugement": jugement, "justification": justification}
        comptes[fi["verdict"]][jugement] += 1
        if fi["verdict"] == "non écrit" and jugement == "oui":
            # la phrase qui dit le fait : l'alignement par la relation (`DECLENCHEURS`) quand la fiche montrait une autre phrase
            titre, phrase, lecture = fi["titre"], fi["phrase"], fi["lecture"]
            if "autre phrase" in justification:
                titre, phrase, lecture = phrase_porteuse(questions[fi["q"]], fi["sujet"], fi["objet"], fi["relation"])
            t = tracer(rejoueur, questions[fi["q"]], fi["sujet"], fi["relation"], fi["objet"], titre, phrase, lecture,
                       base_canonique=base_canonique)
            ligne["trace"] = {k: t[k] for k in ("verdict", "etape", "detail", "rejeu_fidele")} | {"phrase_tracee": phrase}
        lignes.append(ligne)
    estimation = estimer(totaux, lignes)
    # les vrais manques par étape × relation, avec deux exemples par case
    par_etape: Counter = Counter()
    table: dict[str, Counter] = defaultdict(Counter)
    exemples: dict[str, list] = defaultdict(list)
    for li in lignes:
        if "trace" not in li:
            continue
        etape = li["trace"]["verdict"] or "?"
        par_etape[etape] += 1
        table[li["relation"]][etape] += 1
        cle = f"{etape} · {li['relation']}"
        if len(exemples[cle]) < 2:
            exemples[cle].append({"sujet": li["sujet"], "objet": li["objet"], "phrase": li["trace"]["phrase_tracee"], "detail": li["trace"]["detail"]})
    n_manques = sum(par_etape.values())
    rapport = {"echantillon": {v: dict(c) for v, c in comptes.items()}, "totaux_banc": totaux, **estimation,
               "manques_par_etape": dict(par_etape.most_common()), "manques_traces": n_manques,
               # l'extrapolation : chaque « non écrit » jugé oui et tracé représente non_écrit_du_banc / lus de ce verdict faits (6 753 / 300 ≈ 22,5)
               "manques_par_etape_estimes": {e: round(n * totaux.get("non écrit", 0) / max(1, sum(comptes["non écrit"].values())))
                                             for e, n in par_etape.items()},
               "table_relation_etape": {r: dict(c) for r, c in sorted(table.items(), key=lambda kv: -sum(kv[1].values()))},
               "exemples": dict(exemples)}
    return lignes, rapport


def lisible(rapport: dict) -> str:
    """Le rapport en texte : les taux corrigés, le rappel et la précision, la table étape × relation, les exemples."""
    from mesures.tracer_fait import VERDICTS_TRACE
    e = rapport["echantillon"]
    lignes = ["AUDIT DU BANC — échantillon lu (oui / partiel / non)"]
    for v in ("non écrit", "écrit faux", "écrit juste"):
        c = e.get(v, {})
        n = sum(c.values())
        t = rapport["taux"].get(v, 0)
        b = rapport["intervalles_taux"].get(v, (0, 0))
        lignes.append(f"  {v:<12} {n:>4} lus : oui {c.get('oui', 0)}, partiel {c.get('partiel', 0)}, non {c.get('non', 0)}"
                      f"  → taux {100 * t:.1f} % [{100 * b[0]:.1f} ; {100 * b[1]:.1f}]")
    for v, p in rapport["parts"].items():
        lignes.append(f"  {v:<12} parts : " + ", ".join(f"{k} {100 * x:.1f} %" for k, x in p.items()))
    lignes.append(f"  vrais justes ≈ {rapport['vrais_justes']:,}, vrais faux ≈ {rapport['vrais_faux']:,}, vrais manques ≈ {rapport['vrais_manques']:,}"
                  f" sur {rapport['faits_exprimes']:,} faits exprimés")
    r, ri = rapport["rappel"], rapport["rappel_intervalle"]
    p, pi = rapport["precision"], rapport["precision_intervalle"]
    lignes.append(f"  VRAI RAPPEL {100 * r:.1f} % [{100 * ri[0]:.1f} ; {100 * ri[1]:.1f}] · VRAIE PRÉCISION {100 * p:.1f} % [{100 * pi[0]:.1f} ; {100 * pi[1]:.1f}]")
    lignes.append(f"\nVRAIS MANQUES PAR ÉTAPE ({rapport['manques_traces']} « non écrit » jugés oui, tracés ; × {rapport['totaux_banc'].get('non écrit', 0):,}"
                  f" / {sum(rapport['echantillon'].get('non écrit', {}).values())} pour l'estimé)")
    for etape, n in rapport["manques_par_etape"].items():
        lignes.append(f"  {etape:<14} {n:>4}  ≈ {rapport['manques_par_etape_estimes'][etape]:>5,} faits")
    etapes = [x for x in VERDICTS_TRACE if x in rapport["manques_par_etape"]] + [x for x in rapport["manques_par_etape"] if x not in VERDICTS_TRACE]
    lignes.append("\n" + f"{'relation':<24}" + "".join(f"{x[:10]:>11}" for x in etapes) + f"{'total':>7}")
    for rel, c in rapport["table_relation_etape"].items():
        lignes.append(f"{rel:<24}" + "".join(f"{c.get(x, 0):>11}" for x in etapes) + f"{sum(c.values()):>7}")
    lignes.append("\nEXEMPLES (deux par case)")
    for cle, exs in sorted(rapport["exemples"].items()):
        for x in exs:
            lignes.append(f"  [{cle}] ({x['sujet']} → {x['objet']}) {x['detail'][:160]}\n      « {x['phrase'][:220]} »")
    return "\n".join(lignes)


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("action", choices=("preparer", "conclure"))
    p.add_argument("--faits", type=Path, help="les verdicts du banc, un par ligne (banc_extracteur.py --faits)")
    p.add_argument("--jeu", type=Path, default=DONNEES / "jeux" / "2wiki" / "dev.json")
    p.add_argument("--base", type=Path, default=DONNEES / "takalaya" / "2wiki-contextes.rkyv")
    p.add_argument("--jugements", type=Path, default=JUGEMENTS)
    p.add_argument("--fiches", type=Path, default=FICHES)
    p.add_argument("--sortie", type=Path, default=SORTIE, help="sans extension : .jsonl, .json, .txt")
    args = p.parse_args(argv)
    questions = json.loads(args.jeu.read_text(encoding="utf-8"))
    if args.action == "preparer":
        faits = [json.loads(ligne) for ligne in open(args.faits, encoding="utf-8")]
        fiches = [fiche(f, questions[f["q"]]) for f in tirer(faits)]
        args.fiches.parent.mkdir(parents=True, exist_ok=True)
        with open(args.fiches, "w", encoding="utf-8") as f:
            for fi in fiches:
                f.write(json.dumps(fi, ensure_ascii=False) + "\n")
        totaux = Counter(f["verdict"] for f in faits)
        (args.fiches.with_suffix(".totaux.json")).write_text(json.dumps(totaux, ensure_ascii=False), encoding="utf-8")
        print(f"{len(fiches)} fiches → {args.fiches}")
        return
    import takalaya
    fiches = [json.loads(ligne) for ligne in open(args.fiches, encoding="utf-8")]
    totaux = json.loads(args.fiches.with_suffix(".totaux.json").read_text(encoding="utf-8"))
    base = takalaya.Takalaya.load(str(args.base))
    lignes, rapport = conclure(fiches, lire_jugements(args.jugements), totaux, questions, base_canonique=base)
    with open(str(args.sortie) + ".jsonl", "w", encoding="utf-8") as f:
        for li in lignes:
            f.write(json.dumps(li, ensure_ascii=False) + "\n")
    Path(str(args.sortie) + ".json").write_text(json.dumps(rapport, indent=2, ensure_ascii=False), encoding="utf-8")
    texte = lisible(rapport)
    Path(str(args.sortie) + ".txt").write_text(texte, encoding="utf-8")
    print(texte)


if __name__ == "__main__":
    main()
