#!/usr/bin/env python3
"""Le score d'ingestion symétrique : le jugement « le paragraphe dit-il ce fait ? » posé AUSSI sur les « écrit juste » et les « écrit faux »
(mesures honnêtes, décision de l'utilisateur du 27 octobre 2026 ; PLAN-INTELLECT §8.17).

    .venv/bin/python poc/mesures/echantillon_dits.py --faits poc/data/mesures/banc_extracteur.canonique8.faits.jsonl \\
        --fiches poc/data/mesures/echantillon_dits.fiches.jsonl                       # tirer et écrire les fiches à lire
    .venv/bin/python poc/mesures/echantillon_dits.py --faits poc/data/mesures/banc_extracteur.canonique8.faits.jsonl  # le score

À quoi ça sert : le score d'ingestion « exact » du §8.15 divise les « écrit juste » par les faits que les paragraphes disent. Mais le
jugement « dit / pas dit » n'avait été posé que sur les « non écrit » : un « non écrit » dont la phrase ne dit pas le fait sortait du
dénominateur, alors qu'un « écrit juste » dont la phrase ne dit pas le fait restait au numérateur. Exemple réel du problème : le
paragraphe nomme « Warsaw » sans dire « né à », une règle écrit `place of birth: warsaw`, la preuve de 2Wiki dit Warsaw → « écrit juste »,
compté comme un fait dit alors qu'il ne l'est pas. Le filtre était asymétrique.

Ce module tire au hasard (graine notée) N « écrit juste » et M « écrit faux » du banc, et écrit pour chacun une fiche à lire : la phrase
porteuse (`banc_extracteur.phrase_porteuse`, la même règle que pour les « non écrit »), le paragraphe de cette phrase et celui du sujet, ce
que la base a écrit. Chaque fiche lue reçoit, dans `poc/mesures/echantillon_dits.jugements.tsv` :
- `dit` : oui / partiel / non — la même règle que `faits_dits.py` (oui : la phrase, avec son paragraphe, dit la relation telle que 2Wiki la
  pose, un pronom qui renvoie au sujet compte ; partiel : à moitié ou par inférence ; non : l'objet est cité sans que le fait soit dit) ;
- `origine` : pour un « écrit juste », `lecture` (la valeur vient d'une phrase qui dit la relation), `chance` (la base a la bonne valeur
  sans qu'aucune phrase ne dise la relation : une règle a relié deux noms voisins), `inference` (la phrase dit une relation proche d'où la
  valeur se déduit : « born in Paris » pour la nationalité française) ; pour un « écrit faux », `vraiment faux` (la valeur écrite est
  fausse), `autre valeur vraie` (la valeur écrite est une autre valeur vraie : un deuxième pays, l'autre interprète), `même valeur` (la
  base a la bonne entité sous un autre nom ou plus précise — « maría del pilar cordero » pour Mapy Cortés, « highland park » pour Los
  Angeles — : un défaut du banc, pas de la base), `preuve fausse` (le paragraphe contredit la preuve de 2Wiki et la base suit le
  paragraphe : « born in Juliaetta, Idaho » quand 2Wiki dit Orlando) ;
- `phrase` : le texte de la phrase qui dit le fait (vide si aucune).

Le score symétrique, sur la base où l'échantillon a été tiré :
    dits = J·p_J + F·p_F + NE_oui        (p_J : part des « écrit juste » dits, estimée sur l'échantillon ; NE_oui : « non écrit » jugés oui)
    score = J·q_J / dits                 (q_J : part des « écrit juste » dits ET dont la valeur ne vient pas du hasard, origine ≠ chance)
Un « écrit juste » d'origine `chance` est dit mais la base n'a pas la valeur par une lecture (« elmo roper inc. », l'entreprise, écrit
père de Bud Roper : juste au banc par la graphie) : il reste au dénominateur, il sort du numérateur.
avec J = nombre d'« écrit juste », F = nombre d'« écrit faux ». Avec partiels : mêmes formules, « partiel » compté comme dit des deux côtés.
L'intervalle (95 %) : p_J et p_F tirés 20 000 fois dans leur loi a posteriori Beta(k + ½, n − k + ½) (loi de Jeffreys), le score recalculé
à chaque tirage, les quantiles 2,5 % et 97,5 % ; l'intervalle de chaque proportion seule est celui de Wilson.
La vraie précision : (écrit juste ET dit) / (écrit juste + écrit faux) — les faits que la base a écrits pour ce rôle et ce sujet, combien
sont justes ET dits par le texte.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
from collections import Counter
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE_POC))

JUGEMENTS = RACINE_POC / "mesures" / "echantillon_dits.jugements.tsv"
COLONNES = ("id", "verdict", "sujet", "relation", "objet", "titre", "dit", "origine", "phrase", "justification")
DITS_ADMIS = ("oui", "partiel", "non")
ORIGINES_JUSTE = ("lecture", "chance", "inference")
ORIGINES_FAUX = ("vraiment faux", "autre valeur vraie", "même valeur", "preuve fausse")
GRAINE = 27          # le 27 octobre 2026
TIRAGE = {"écrit juste": 300, "écrit faux": 100}


def tirer(faits: list[dict], verdict: str, n: int, graine: int = GRAINE) -> list[int]:
    """Les rangs (dans `faits`) de `n` faits de ce verdict, tirés sans remise par `random.Random(graine)`, dans l'ordre du tirage.

    Exemple : 28 559 « écrit juste », n = 300, graine 27 → 300 rangs distincts ; le même appel rend toujours les mêmes.
    Ce qu'elle fait : liste les rangs du verdict, puis `sample`. La graine est propre à chaque verdict (graine + rang du verdict dans
    `TIRAGE`) pour que tirer 100 « écrit faux » ne dépende pas du nombre d'« écrit juste » tirés."""
    rangs = [i for i, f in enumerate(faits) if f["verdict"] == verdict]
    decalage = list(TIRAGE).index(verdict) if verdict in TIRAGE else 0
    return random.Random(graine + decalage).sample(rangs, min(n, len(rangs)))


def fiche(fait: dict, question: dict, ident: str) -> dict:
    """La fiche à lire d'un fait : la phrase porteuse, son paragraphe, le paragraphe du sujet, ce que la base a écrit.

    Exemple : (Xawery Żuławski, mother, Małgorzata Braunek), « écrit juste », base `parent{enfant: xawery żuławski, mere: małgorzata
    braunek}` → la phrase « … son of the actress Małgorzata Braunek … » de l'article « Xawery Żuławski », et le paragraphe entier.
    Ce qu'elle fait : un « écrit juste » n'a pas de phrase dans le banc (le banc s'arrête au premier fait trouvé) : la phrase est cherchée
    par `phrase_porteuse`, la même règle que pour les « non écrit » ; un « écrit faux » garde la sienne."""
    from mesures.banc_extracteur import phrase_porteuse
    titre, phrase, mode = fait.get("titre", ""), fait.get("phrase", ""), fait.get("lecture", "")
    if not phrase:
        titre, phrase, mode = phrase_porteuse(question, fait["sujet"], fait["objet"], fait["relation"])
    contexte = {t: " ".join(p.strip() for p in ps) for t, ps in question.get("context", [])}
    from ingestion.entites import forme_du_titre
    sujet_paragraphe = next((t for t in contexte if forme_du_titre(t) == forme_du_titre(fait["sujet"])), "")
    d = {"id": ident, "verdict": fait["verdict"], "q": fait["q"], "f": fait["f"], "sujet": fait["sujet"], "relation": fait["relation"],
         "objet": fait["objet"], "base": fait.get("base", []), "strict": fait.get("strict", ""), "titre": titre, "phrase": phrase,
         "lecture": mode, "question": question.get("question", ""), "paragraphe": contexte.get(titre, "")}
    if sujet_paragraphe and sujet_paragraphe != titre:
        d["titre_du_sujet"] = sujet_paragraphe
        d["paragraphe_du_sujet"] = contexte[sujet_paragraphe]
    for k in ("faux_valeurs_vraies", "strict_valeurs_vraies"):
        if fait.get(k):
            d[k] = fait[k]
    return d


def fiches_de_l_echantillon(faits: list[dict], questions: list[dict], graine: int = GRAINE, tirage: dict | None = None) -> list[dict]:
    """Toutes les fiches : `tirage` (par défaut 300 « écrit juste », 100 « écrit faux ») tirés par `tirer`, identifiants `ej-000`, `ef-000`."""
    sortie = []
    for verdict, n in (tirage or TIRAGE).items():
        prefixe = "ej" if verdict == "écrit juste" else "ef"
        for k, rang in enumerate(tirer(faits, verdict, n, graine)):
            sortie.append(fiche(faits[rang], questions[faits[rang]["q"]], f"{prefixe}-{k:03d}"))
    return sortie


def charger_jugements(chemin: Path = JUGEMENTS) -> list[dict]:
    """Les jugements de l'échantillon, une ligne par fiche lue ; refuse un `dit` ou une `origine` hors des valeurs admises."""
    lignes = []
    for numero, ligne in enumerate(Path(chemin).read_text(encoding="utf-8").splitlines(), 1):
        if not ligne.strip() or ligne.startswith("#"):
            continue
        champs = ligne.split("\t")
        if len(champs) != len(COLONNES):
            raise ValueError(f"{chemin}:{numero} : {len(champs)} colonnes au lieu de {len(COLONNES)}")
        d = dict(zip(COLONNES, champs))
        if d["dit"] not in DITS_ADMIS:
            raise ValueError(f"{chemin}:{numero} : dit « {d['dit']} »")
        admises = ORIGINES_JUSTE if d["verdict"] == "écrit juste" else ORIGINES_FAUX
        if d["origine"] not in admises:
            raise ValueError(f"{chemin}:{numero} : origine « {d['origine']} » pour un {d['verdict']}")
        lignes.append(d)
    return lignes


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """L'intervalle de Wilson (95 %) d'une proportion k / n. Exemple : (270, 300) → (0,861 ; 0,930)."""
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    demi = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return (max(0.0, centre - demi), min(1.0, centre + demi))


def score_symetrique(faits: list[dict], jugements_non_ecrit: dict, echantillon: list[dict], tirages: int = 20000,
                     graine: int = GRAINE) -> dict:
    """Le score d'ingestion symétrique et la vraie précision, extrapolés de l'échantillon lu, avec leurs intervalles à 95 %.

    Exemple (chiffres de forme) : J = 28 559 écrit juste dont 270 / 300 dits, F = 586 écrit faux dont 80 / 100 dits, NE_oui = 494 →
    dits = 28 559 × 0,9 + 586 × 0,8 + 494 = 26 666, score = 25 703 / 26 666 = 96,4 % ; vraie précision = 25 703 / 29 145 = 88,2 %.
    Ce qu'elle fait : compte les verdicts du banc et les « non écrit » jugés (`faits_dits.score_ingestion`) ; compte les `dit` de
    l'échantillon par verdict ; calcule les deux scores (dits clairement, avec partiels) et la vraie précision au point estimé ; les
    intervalles par tirages de la loi a posteriori de Jeffreys des proportions (voir l'en-tête)."""
    import numpy as np
    from mesures.faits_dits import score_ingestion
    base = score_ingestion(faits, jugements_non_ecrit)
    J, F = base["ecrit_juste"], base["ecrit_faux"]
    ne_oui, ne_partiel = base["non_ecrit_oui"], base["non_ecrit_partiel"]
    comptes = {v: Counter(d["dit"] for d in echantillon if d["verdict"] == v) for v in ("écrit juste", "écrit faux")}
    origines = {v: Counter(d["origine"] for d in echantillon if d["verdict"] == v) for v in ("écrit juste", "écrit faux")}
    rng = np.random.default_rng(graine)
    sortie = {"brut": {"ecrit_juste": J, "faits": base["faits"], "taux": round(J / base["faits"], 4) if base["faits"] else None},
              "asymetrique": {"score_dits": base["score_dits"], "dits": base["dits"], "score_avec_partiels": base["score_avec_partiels"],
                              "dits_avec_partiels": base["dits_avec_partiels"]},
              "ecrit_juste": J, "ecrit_faux": F, "non_ecrit_oui": ne_oui, "non_ecrit_partiel": ne_partiel, "non_juge": base["non_juge"],
              "echantillon": {v: {"lus": sum(c.values()), **{k: c.get(k, 0) for k in DITS_ADMIS}, "origines": dict(origines[v])}
                              for v, c in comptes.items()}}
    lus_justes = [d for d in echantillon if d["verdict"] == "écrit juste"]
    for nom, admis in (("dits", ("oui",)), ("avec_partiels", ("oui", "partiel"))):
        nj, kj = sum(comptes["écrit juste"].values()), sum(comptes["écrit juste"][a] for a in admis)
        kj_lu = sum(d["dit"] in admis and d["origine"] != "chance" for d in lus_justes)
        nf, kf = sum(comptes["écrit faux"].values()), sum(comptes["écrit faux"][a] for a in admis)
        ne = ne_oui + (ne_partiel if nom == "avec_partiels" else 0)
        if not nj:
            continue
        kf_meme = sum(d["dit"] in admis and d["origine"] == "même valeur" for d in echantillon if d["verdict"] == "écrit faux")
        pj, qj, pf = kj / nj, kj_lu / nj, (kf / nf if nf else 1.0)
        numerateur = J * qj
        denominateur = J * pj + F * pf + ne
        # tirage joint des trois parts des « écrit juste » (dit et lu / dit par chance / non dit) : loi de Dirichlet de Jeffreys
        trois = rng.dirichlet([kj_lu + 0.5, kj - kj_lu + 0.5, nj - kj + 0.5], tirages)
        qj_t, pj_t = trois[:, 0], trois[:, 0] + trois[:, 1]
        pf_t = rng.beta(kf + 0.5, nf - kf + 0.5, tirages) if nf else np.ones(tirages)
        score_t = J * qj_t / (J * pj_t + F * pf_t + ne)
        precision_t = J * qj_t / (J + F)
        sortie[nom] = {"part_justes_dits": round(pj, 4), "part_justes_dits_wilson": [round(x, 4) for x in wilson(kj, nj)],
                       "justes_dits_lus": f"{kj}/{nj}", "justes_dits_et_lus": f"{kj_lu}/{nj}", "part_justes_dits_et_lus": round(qj, 4),
                       "part_justes_dits_et_lus_wilson": [round(x, 4) for x in wilson(kj_lu, nj)], "part_faux_dits": round(pf, 4),
                       "part_faux_dits_wilson": [round(x, 4) for x in wilson(kf, nf)] if nf else None, "faux_dits_lus": f"{kf}/{nf}",
                       "justes_et_dits_estimes": round(numerateur), "dits_estimes": round(denominateur),
                       "score": round(numerateur / denominateur, 4),
                       "score_ic95": [round(float(np.quantile(score_t, 0.025)), 4), round(float(np.quantile(score_t, 0.975)), 4)],
                       "vraie_precision": round(numerateur / (J + F), 4),
                       "vraie_precision_ic95": [round(float(np.quantile(precision_t, 0.025)), 4),
                                                round(float(np.quantile(precision_t, 0.975)), 4)],
                       # les « non écrit » jamais jugés comptés comme dits (la borne basse, comme au §8.15)
                       "score_borne_basse": round(numerateur / (denominateur + base["non_juge"]), 4),
                       # la lecture corrige le banc DES DEUX CÔTÉS : un « écrit faux » dit dont la base a la même entité sous un autre nom
                       # (« même valeur ») est un juste que le banc rate, comme un « écrit juste » d'origine chance est un faux qu'il compte
                       "faux_dits_meme_valeur_lus": f"{kf_meme}/{nf}",
                       "score_lu_des_deux_cotes": round((numerateur + F * kf_meme / max(nf, 1)) / denominateur, 4)}
    return sortie


def lisible(s: dict) -> list[str]:
    """Le texte du score symétrique : le brut d'abord, puis l'asymétrique (§8.15), puis le symétrique avec ses dénominateurs."""
    def p(x):
        return f"{x:.1%}" if isinstance(x, (int, float)) else "—"
    b, a = s["brut"], s["asymetrique"]
    l = [f"BRUT : écrit juste {b['ecrit_juste']:,} / {b['faits']:,} faits de preuve = {p(b['taux'])}",
         f"ASYMÉTRIQUE (§8.15, dit jugé sur les seuls « non écrit ») : {s['ecrit_juste']:,} / {a['dits']:,} = {p(a['score_dits'])} · avec "
         f"partiels {s['ecrit_juste']:,} / {a['dits_avec_partiels']:,} = {p(a['score_avec_partiels'])}"]
    e = s["echantillon"]
    l.append(f"ÉCHANTILLON LU : écrit juste {e['écrit juste']['lus']} (dit oui {e['écrit juste']['oui']}, partiel {e['écrit juste']['partiel']}, "
             f"non {e['écrit juste']['non']} ; origines {e['écrit juste']['origines']}) · écrit faux {e['écrit faux']['lus']} (dit oui "
             f"{e['écrit faux']['oui']}, partiel {e['écrit faux']['partiel']}, non {e['écrit faux']['non']} ; {e['écrit faux']['origines']})")
    for nom, titre in (("dits", "dits clairement"), ("avec_partiels", "avec partiels")):
        x = s.get(nom)
        if not x:
            continue
        l.append(f"SYMÉTRIQUE, {titre} : (écrit juste ET dit) {x['justes_et_dits_estimes']:,} / dits {x['dits_estimes']:,} = {p(x['score'])} "
                 f"[IC 95 % {p(x['score_ic95'][0])} ; {p(x['score_ic95'][1])}] — justes dits {x['justes_dits_lus']} "
                 f"({p(x['part_justes_dits'])}, Wilson {p(x['part_justes_dits_wilson'][0])}–{p(x['part_justes_dits_wilson'][1])}), dont lus (origine ≠ "
                 f"chance) {x['justes_dits_et_lus']}, faux dits "
                 f"{x['faux_dits_lus']} ; vraie précision (écrit juste ET dit) / écrits {x['justes_et_dits_estimes']:,} / "
                 f"{s['ecrit_juste'] + s['ecrit_faux']:,} = {p(x['vraie_precision'])} [{p(x['vraie_precision_ic95'][0])} ; "
                 f"{p(x['vraie_precision_ic95'][1])}] ; borne basse (non jugés {s['non_juge']:,} comptés dits) {p(x['score_borne_basse'])} ; "
                 f"lu des deux côtés (+ faux dits de même valeur {x['faux_dits_meme_valeur_lus']}) {p(x['score_lu_des_deux_cotes'])}")
    return l


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--faits", type=Path, default=RACINE_POC / "data" / "mesures" / "banc_extracteur.canonique8.faits.jsonl")
    p.add_argument("--jeu", type=Path, default=RACINE_POC / "data" / "jeux" / "2wiki" / "dev.json")
    p.add_argument("--graine", type=int, default=GRAINE)
    p.add_argument("--fiches", type=Path, default=None, help="écrire les fiches de l'échantillon (JSONL) à lire, au lieu du score")
    p.add_argument("--jugements", type=Path, default=JUGEMENTS)
    p.add_argument("--jugements-non-ecrit", type=Path, default=RACINE_POC / "mesures" / "faits_dits.jugements.tsv")
    p.add_argument("--json", type=Path, default=None, help="écrire aussi le score en JSON")
    a = p.parse_args(argv)
    from mesures.faits_dits import charger_jugements as charger_non_ecrit, lire_faits
    faits = lire_faits(a.faits)
    if a.fiches:
        questions = json.loads(a.jeu.read_text(encoding="utf-8"))
        fiches = fiches_de_l_echantillon(faits, questions, a.graine)
        a.fiches.parent.mkdir(parents=True, exist_ok=True)
        with open(a.fiches, "w", encoding="utf-8") as f:
            for x in fiches:
                f.write(json.dumps(x, ensure_ascii=False) + "\n")
        print(f"{len(fiches)} fiches (graine {a.graine}) → {a.fiches}")
        return
    s = score_symetrique(faits, charger_non_ecrit(a.jugements_non_ecrit), charger_jugements(a.jugements))
    if a.json:
        a.json.write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")
    print("\n".join(lisible(s)))


if __name__ == "__main__":
    main()
