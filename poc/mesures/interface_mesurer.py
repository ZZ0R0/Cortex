#!/usr/bin/env python3
"""Les mesures de l'interface générative (PLAN-INTELLECT §8.6) : la langue (chrF, BLEU), la fidélité par relecture (rappel des faits,
taux d'invention avant et après la vérification), la part des sorties au gabarit ; puis les réponses aux questions de 2Wiki.

    .venv/bin/python poc/mesures/interface_mesurer.py faits --partage test
    .venv/bin/python poc/mesures/interface_mesurer.py faits --partage eval-externes --limite 3000
    .venv/bin/python poc/mesures/interface_mesurer.py questions --nombre 200
    .venv/bin/python poc/mesures/interface_mesurer.py lire        # les fiches à juger (60 sorties de faits, 40 réponses) en .tsv

À quoi ça sert : dire, chiffres à l'appui, si l'interface écrit juste (la phrase ressemble à celle de Wikipédia), fidèle (elle dit les
faits donnés, et rien d'autre) et souvent sans repli.

- **chrF** (Popović, 2015) : F-mesure (β = 2, le rappel compte deux fois) des n-grammes de caractères (n = 1 à 6, sans les espaces) de la
  phrase produite contre la phrase de référence, sommés sur tout le corpus (la définition de sacrebleu, recodée ici : sacrebleu n'est pas
  installé). **BLEU** (Papineni et al., 2002) : moyenne géométrique des précisions des n-grammes de mots (n = 1 à 4, mots et ponctuation
  séparés), pénalité de brièveté, sur le corpus. Exemple : référence « Ruth is an impact crater on Venus. », produite « Ruth is a crater
  on Venus. » → chrF et BLEU baissent (« an impact » manque), sans être à zéro.
- **La fidélité** (`interface_verifier.py`) : le **rappel** (part des faits de l'entrée dont l'objet est écrit dans la phrase ; et part
  que le lecteur V2 relit), le **taux d'invention** (part des phrases où la relecture trouve au moins une invention : un nom, une date, un
  nombre hors des faits, ou un fait lu absent des faits). « Avant » : la première phrase du faisceau ; « après » : la phrase que
  l'interface rend (la première du faisceau qui passe la relecture, sinon le gabarit). La même relecture sur les phrases de référence donne
  ses fausses alertes (une phrase de référence n'invente rien par construction du jeu, à 6 % de bruit d'alignement près).
- **Les questions** : 200 questions du dev de 2Wiki tirées au sort, la trace de `compose.py` (ses sauts) mise en faits ; la phrase
  contient-elle la réponse de la trace, la réponse attendue (quand la trace est juste), est-elle vérifiée, un refus quand la trace n'a pas
  le fait.

Sorties : `poc/data/mesures/interface.<partage>.jsonl` (une ligne par exemple) et `interface.mesures.json` / `.txt` (le résumé, une clé par
mesure lancée).
"""

from __future__ import annotations

import argparse
import gzip
import json
import math
import random
import re
import sys
import time
from collections import Counter
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

DOSSIER_MESURES = RACINE_POC / "data" / "mesures"
DOSSIER_JEU = RACINE_POC / "data" / "jeux" / "interface"
RESUME = DOSSIER_MESURES / "interface.mesures.json"


# ── chrF et BLEU ──
def _ngrammes(suite, n: int) -> Counter:
    return Counter(tuple(suite[i:i + n]) for i in range(len(suite) - n + 1))


def chrf(produites: list[str], references: list[str], ordre: int = 6, beta: float = 2.0) -> float:
    """Le chrF de corpus (×100) : par ordre n, les n-grammes de caractères (sans espaces) communs, produits et de référence, sommés sur le
    corpus ; précision et rappel moyens sur les ordres ; F_β. Exemple : chrf([« abc »], [« abc »]) → 100."""
    communs, prod, ref = [0] * ordre, [0] * ordre, [0] * ordre
    for p, r in zip(produites, references):
        a, b = p.replace(" ", ""), r.replace(" ", "")
        for n in range(1, ordre + 1):
            ga, gb = _ngrammes(a, n), _ngrammes(b, n)
            communs[n - 1] += sum((ga & gb).values())
            prod[n - 1] += sum(ga.values())
            ref[n - 1] += sum(gb.values())
    precisions = [c / p if p else 0.0 for c, p in zip(communs, prod)]
    rappels = [c / r if r else 0.0 for c, r in zip(communs, ref)]
    P, R = sum(precisions) / ordre, sum(rappels) / ordre
    if P + R == 0:
        return 0.0
    return 100 * (1 + beta ** 2) * P * R / (beta ** 2 * P + R)


def mots_bleu(texte: str) -> list[str]:
    """Les mots d'une phrase pour BLEU : mots et signes séparés (« Venus. » → « Venus », « . »)."""
    return re.findall(r"\w+|[^\w\s]", texte)


def bleu(produites: list[str], references: list[str], ordre: int = 4) -> float:
    """Le BLEU de corpus (×100), une référence par phrase, sans lissage. Exemple : bleu([« a b c d »], [« a b c d »]) → 100."""
    communs, totaux = [0] * ordre, [0] * ordre
    lp = lr = 0
    for p, r in zip(produites, references):
        a, b = mots_bleu(p), mots_bleu(r)
        lp += len(a)
        lr += len(b)
        for n in range(1, ordre + 1):
            ga, gb = _ngrammes(a, n), _ngrammes(b, n)
            communs[n - 1] += sum((ga & gb).values())
            totaux[n - 1] += max(0, len(a) - n + 1)
    if not lp or any(c == 0 for c in communs):
        return 0.0
    log_p = sum(math.log(c / t) for c, t in zip(communs, totaux)) / ordre
    penalite = 1.0 if lp > lr else math.exp(1 - lr / lp)
    return 100 * penalite * math.exp(log_p)


def ecrire_resume(cle: str, valeurs: dict) -> None:
    """Ajoute (ou remplace) une mesure dans `interface.mesures.json` et réécrit le `.txt` lisible."""
    DOSSIER_MESURES.mkdir(parents=True, exist_ok=True)
    resume = json.load(open(RESUME, encoding="utf-8")) if RESUME.exists() else {}
    resume[cle] = valeurs
    json.dump(resume, open(RESUME, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    lignes = []
    for k, v in resume.items():
        lignes.append(f"== {k}")
        for x, y in v.items():
            lignes.append(f"  {x:<44} {y}")
    RESUME.with_suffix(".txt").write_text("\n".join(lignes) + "\n", encoding="utf-8")


def _taux(n: int, total: int) -> float:
    return round(n / max(1, total), 4)


def mesurer_faits(partage: str, limite: int | None, largeur: int = 5, graine: int = 0) -> dict:
    """Les mesures d'un partage du jeu faits → phrase (voir le docstring du module)."""
    from intellect.interface_generative import mettre_en_phrases
    from intellect.interface_verifier import Entree
    from intellect import interface_generative
    paires = [json.loads(l) for l in gzip.open(DOSSIER_JEU / f"{partage}.jsonl.gz", "rt", encoding="utf-8")]
    if limite and len(paires) > limite:
        paires = random.Random(graine).sample(paires, limite)
    t0 = time.time()
    resultats = []
    for k in range(0, len(paires), 512):
        lot = paires[k:k + 512]
        resultats += mettre_en_phrases([{"faits": [tuple(f) for f in p["faits"]]} for p in lot], largeur=largeur)
        print(f"  {partage} : {k + len(lot):,} / {len(paires):,} · {time.time() - t0:.0f} s", flush=True)
    # la relecture des premières phrases du faisceau (« avant ») et des références
    verif = interface_generative.verificateur()
    entrees = [Entree([tuple(f) for f in p["faits"]]) for p in paires]
    premieres = [r["candidats"][0][0] if r["candidats"] else r["phrase"] for r in resultats]
    avant = verif.relire(premieres, entrees)
    refs = verif.relire([p["sortie"] for p in paires], entrees)
    apres = [r["relecture"] for r in resultats]
    finales = [r["phrase"] for r in resultats]
    gabarits = [interface_generative.phrase_gabarit(None, [tuple(f) for f in p["faits"]]) for p in paires]
    references = [p["sortie"] for p in paires]
    n = len(paires)

    def fidelite(relectures) -> dict:
        faits = sum(x.faits_connus for x in relectures)
        return {"rappel_ecrit": _taux(faits - sum(len(x.omissions) for x in relectures), faits),
                "rappel_relu": _taux(sum(x.faits_relus for x in relectures), faits),
                "invention": _taux(sum(not x.sans_invention for x in relectures), n),
                "defaut_d_ecriture": _taux(sum(bool(x.defauts) for x in relectures), n),
                "non_verifiee": _taux(sum(not x.verifiee for x in relectures), n),
                "invention_mots": _taux(sum(bool(x.inventions_mots) for x in relectures), n),
                "invention_relue": _taux(sum(bool(x.inventions_relues) for x in relectures), n)}

    valeurs = {"exemples": n, "faits": sum(len(p["faits"]) for p in paires),
               "chrF_avant": round(chrf(premieres, references), 2), "BLEU_avant": round(bleu(premieres, references), 2),
               "chrF_apres": round(chrf(finales, references), 2), "BLEU_apres": round(bleu(finales, references), 2),
               "chrF_gabarit_seul": round(chrf(gabarits, references), 2), "BLEU_gabarit_seul": round(bleu(gabarits, references), 2),
               **{f"{k}_avant": v for k, v in fidelite(avant).items()},
               **{f"{k}_apres": v for k, v in fidelite(apres).items()},
               **{f"{k}_reference": v for k, v in fidelite(refs).items()},
               "part_modele_rang1": _taux(sum(r["source"] == "modele" and r["rang"] == 0 for r in resultats), n),
               "part_modele_rang2a5": _taux(sum(r["source"] == "modele" and (r["rang"] or 0) > 0 for r in resultats), n),
               "part_gabarit": _taux(sum(r["source"] == "gabarit" for r in resultats), n),
               "identique_reference": _taux(sum(f == p for f, p in zip(finales, references)), n),
               "duree_s": round(time.time() - t0, 1)}
    with open(DOSSIER_MESURES / f"interface.{partage}.jsonl", "w", encoding="utf-8") as f:
        for p, r, a, ref in zip(paires, resultats, avant, refs):
            f.write(json.dumps({"titre": p["titre"], "entree": r["entree"], "reference": p["sortie"], "phrase": r["phrase"],
                                "source": r["source"], "rang": r["rang"], "verifiee": r["verifiee"],
                                "premiere": a.phrase, "premiere_verifiee": a.verifiee,
                                "inventions_premiere": a.inventions_mots + [" | ".join(x) for x in a.inventions_relues],
                                "omissions": [" | ".join(x) for x in r["relecture"].omissions],
                                "reference_verifiee": ref.verifiee}, ensure_ascii=False) + "\n")
    ecrire_resume(f"faits · {partage}", valeurs)
    print(json.dumps(valeurs, indent=1, ensure_ascii=False))
    return valeurs


def contient_reponse(phrase: str, reponse: str | None) -> bool:
    """La phrase écrit-elle la réponse ? Un nom : tous ses mots (hors mots-outils) dans la phrase, ou un gentilé / pays équivalent ; une
    date : la même date (année, et mois et jour s'ils sont donnés) ; « yes » / « no » : la phrase commence par Yes / No."""
    from intellect.interface_generative import valeur_normalisee
    from intellect.interface_jeu import MOTS_OUTILS, cle
    from intellect.interface_questions import est_date_iso
    from intellect.interface_verifier import DATE_ECRITE, _gentiles, date_couverte, date_en_tuple
    if not reponse:
        return False
    r = valeur_normalisee(reponse)
    if cle(r) in ("yes", "no"):
        return cle(phrase).startswith(cle(r))
    if est_date_iso(r) or DATE_ECRITE.fullmatch(r.strip()):
        voulue = date_en_tuple(r)
        for m in DATE_ECRITE.finditer(phrase):
            t = date_en_tuple(m.group())
            if t and voulue and t[0] == voulue[0] and (not voulue[1] or t[1] == voulue[1]) and (not voulue[2] or t[2] == voulue[2]):
                return True
        return False
    texte = f" {cle(phrase)} "
    mots = [m for m in cle(r).split() if m not in MOTS_OUTILS]
    if mots and all(f" {m} " in texte for m in mots):
        return True
    g = _gentiles()
    equivalents = g["vers_gentiles"].get(cle(r), set()) | g["vers_pays"].get(cle(r), set())
    return any(f" {e} " in texte for e in equivalents)


def mesurer_questions(nombre: int, graine: int = 0, traces: Path | None = None, source: str = "compose") -> dict:
    """Les réponses en phrase de `nombre` questions du dev de 2Wiki (traces de compose.py, ou marches du marcheur appris avec
    `source="marcheur"` ; voir le docstring du module)."""
    from intellect.interface_generative import faits_de_trace, faits_du_marcheur, mettre_en_phrases, textes_de_question
    from intellect.interface_questions import INCONNU
    defaut = "dev.json.compose.2wiki-contextes.jsonl" if source == "compose" else "dev.json.marcheur.tout2.test.jsonl"
    traces = traces or RACINE_POC / "data" / "jeux" / "2wiki" / defaut
    questions = {q["question"]: q for q in json.load(open(RACINE_POC / "data" / "jeux" / "2wiki" / "dev.json", encoding="utf-8"))}
    lignes = [json.loads(l) for l in open(traces, encoding="utf-8")]
    lignes = [t for t in lignes if t.get("raison") != "gabarit inconnu" and t["question"] in questions]
    tirage = random.Random(graine).sample(lignes, min(nombre, len(lignes)))
    lire_faits = faits_de_trace if source == "compose" else faits_du_marcheur
    demandes = []
    for t in tirage:
        faits, reponse = lire_faits(t, textes_de_question(questions[t["question"]]))
        demandes.append({"question": t["question"], "faits": faits, "reponse": reponse, "type": t["type"]})
    t0 = time.time()
    resultats = mettre_en_phrases(demandes)
    sortie = []
    for t, d, r in zip(tirage, demandes, resultats):
        complet = bool(d["faits"]) and not any(INCONNU in (s, o) for s, _, o in d["faits"]) and d["reponse"] is not None
        refus = "i don't know" in r["phrase"].lower()
        sortie.append({"question": t["question"], "type": t["type"], "faits": d["faits"], "reponse_trace": d["reponse"],
                       "attendu": t["attendu"], "trace_juste": t["juste"], "complet": complet, "phrase": r["phrase"],
                       "source": r["source"], "verifiee": r["verifiee"], "refus": refus,
                       "contient_reponse_trace": contient_reponse(r["phrase"], d["reponse"]) if complet else None,
                       "contient_attendu": contient_reponse(r["phrase"], t["attendu"]),
                       "omissions": [" | ".join(x) for x in (r["relecture"].omissions if r["relecture"] else [])],
                       "candidats": r["candidats"]})
    complets = [s for s in sortie if s["complet"]]
    justes = [s for s in sortie if s["trace_juste"]]
    incomplets = [s for s in sortie if not s["complet"]]
    valeurs = {"questions": len(sortie), "traces_completes": len(complets), "traces_justes": len(justes),
               "contient_reponse_trace (complètes)": _taux(sum(s["contient_reponse_trace"] for s in complets), len(complets)),
               "contient_attendu (traces justes)": _taux(sum(s["contient_attendu"] for s in justes), len(justes)),
               "verifiee": _taux(sum(s["verifiee"] for s in sortie), len(sortie)),
               "part_modele": _taux(sum(s["source"] == "modele" for s in sortie), len(sortie)),
               "part_gabarit": _taux(sum(s["source"] == "gabarit" for s in sortie), len(sortie)),
               "refus (traces incomplètes)": _taux(sum(s["refus"] for s in incomplets), len(incomplets)),
               "refus (traces complètes)": _taux(sum(s["refus"] for s in complets), len(complets)),
               "omissions_par_question": round(sum(len(s["omissions"]) for s in sortie) / max(1, len(sortie)), 3),
               "par_type": {ty: _taux(sum(s["contient_reponse_trace"] for s in complets if s["type"] == ty),
                                      sum(1 for s in complets if s["type"] == ty)) for ty in sorted({s["type"] for s in complets})},
               "duree_s": round(time.time() - t0, 1)}
    nom = "questions" if source == "compose" else "questions-marcheur"
    with open(DOSSIER_MESURES / f"interface.{nom}.jsonl", "w", encoding="utf-8") as f:
        for s in sortie:
            f.write(json.dumps(s, ensure_ascii=False) + "\n")
    ecrire_resume(f"questions · 2Wiki dev ({'compose.py' if source == 'compose' else 'marcheur'})", valeurs)
    print(json.dumps(valeurs, indent=1, ensure_ascii=False))
    return valeurs


def fiches_a_lire(graine: int = 1) -> None:
    """Les fiches à juger, en .tsv (colonne « jugement » vide : fidèle / invente / omet / mal écrite) : 30 sorties du test, 30 de
    eval-externes, 40 réponses aux questions."""
    hasard = random.Random(graine)
    colonnes = ["partage", "entree", "reference", "phrase", "source", "verifiee", "omissions", "jugement", "note"]
    lignes = []
    for partage, n in (("test", 30), ("eval-externes", 30)):
        ex = [json.loads(l) for l in open(DOSSIER_MESURES / f"interface.{partage}.jsonl", encoding="utf-8")]
        for e in hasard.sample(ex, n):
            lignes.append([partage, e["entree"], e["reference"], e["phrase"], e["source"], str(e["verifiee"]), "; ".join(e["omissions"]),
                           "", ""])
    ex = [json.loads(l) for l in open(DOSSIER_MESURES / "interface.questions.jsonl", encoding="utf-8")]
    for e in hasard.sample(ex, 40):
        lignes.append(["questions", e["question"] + " || " + " ; ".join(" | ".join(f) for f in e["faits"]) + f" || réponse {e['reponse_trace']}",
                       e["attendu"], e["phrase"], e["source"], str(e["verifiee"]), "; ".join(e["omissions"]), "", ""])
    chemin = DOSSIER_MESURES / "interface.jugements.tsv"
    with open(chemin, "w", encoding="utf-8") as f:
        f.write("\t".join(colonnes) + "\n")
        for l in lignes:
            f.write("\t".join(x.replace("\t", " ").replace("\n", " ") for x in l) + "\n")
    print(f"{len(lignes)} fiches → {chemin}")


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("action", choices=("faits", "questions", "lire"))
    p.add_argument("--partage", default="test")
    p.add_argument("--limite", type=int, default=None)
    p.add_argument("--nombre", type=int, default=200)
    p.add_argument("--largeur", type=int, default=5)
    p.add_argument("--source", choices=("compose", "marcheur"), default="compose")
    args = p.parse_args(argv)
    if args.action == "faits":
        mesurer_faits(args.partage, args.limite, args.largeur)
    elif args.action == "questions":
        mesurer_questions(args.nombre, source=args.source)
    else:
        fiches_a_lire()


if __name__ == "__main__":
    main()
