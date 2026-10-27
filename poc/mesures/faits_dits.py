#!/usr/bin/env python3
"""Le score d'ingestion exact : « écrit juste » rapporté aux faits que les paragraphes DISENT (PLAN-INTELLECT §8.15).

    .venv/bin/python poc/mesures/faits_dits.py --faits poc/data/mesures/banc_extracteur.canonique6.faits.jsonl          # le score
    .venv/bin/python poc/mesures/faits_dits.py --faits … --fiches poc/data/mesures/faits_dits.fiches.jsonl              # à lire
    .venv/bin/python poc/mesures/faits_dits.py --consolider                                                             # une fois

À quoi ça sert : le banc (`banc_extracteur.py`) range en « non écrit » un fait de preuve dont une phrase du contexte contient les deux noms
et dont la base n'a rien. Mais une phrase qui contient les deux noms ne dit pas toujours le fait : « Nemtsov criticized … the Sochi
Olympics » contient « Sochi » sans dire que Boris Nemtsov y est né. Ces faits-là ne peuvent pas être écrits ; les compter au dénominateur
fait passer pour un défaut de l'ingestion ce qui est une limite du texte. Chaque « non écrit » est donc lu une fois par un humain (ou un
agent qui lit vraiment la phrase) et reçoit un jugement :
- `oui` : la phrase, avec son paragraphe (un pronom qui renvoie au sujet compte), dit la relation telle que 2Wiki la pose ;
- `partiel` : à moitié ou par inférence (« killed by an arrow while besieging Viseu » pour le lieu de mort) ;
- `non` : elle cite l'objet sans dire le fait.

Exemple : sur la base canonique6, écrit juste 28 331, écrit faux 687, non écrit 1 854 dont (après lecture) N oui, M partiel ; le score
« dits clairement » est 28 331 / (28 331 + 687 + N), le score « avec partiels » 28 331 / (28 331 + 687 + N + M). Les « absent des
paragraphes » sont dehors (aucune phrase ne porte les deux noms) ; les « écrit faux » restent au dénominateur (la base a écrit une valeur
pour ce rôle : le fait est réputé dit).

La règle des jugements : un fait est identifié par la clé `sujet|relation|objet|titre` (le titre du paragraphe qui porte la phrase,
`phrase_porteuse` du banc : il ne dépend que du jeu, pas de la base). Un fait jugé une fois garde son jugement. Un « non écrit » nouveau,
jamais jugé, est compté à part (« non jugé ») — jamais deviné : le score est donné sans lui, avec la borne basse qu'il aurait s'il était dit.

Le fichier des jugements, `poc/mesures/faits_dits.jugements.tsv` : une ligne par fait, colonnes `sujet relation objet titre jugement
justification source` (source = l'identifiant de l'audit d'origine : `ne-012` de `audit_non_ecrit`, `nonecrit-001` de `audit_banc`,
`fd-0042` de cette campagne).
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE_POC))

JUGEMENTS = RACINE_POC / "mesures" / "faits_dits.jugements.tsv"
COLONNES = ("sujet", "relation", "objet", "titre", "jugement", "justification", "source")
JUGEMENTS_ADMIS = ("oui", "partiel", "non")
ENTETE = """# Les jugements des faits « non écrit » du banc de 2Wiki (PLAN-INTELLECT §8.15) : la phrase porteuse, avec son paragraphe, dit-elle la
# relation telle que 2Wiki la pose ? oui / partiel (à moitié, par inférence) / non (elle cite l'objet sans dire le fait). Un pronom qui
# renvoie au sujet compte. Clé : sujet|relation|objet|titre (titre = le paragraphe de la phrase porteuse). Un fait jugé garde son jugement.
# Sources : ne-* = audit_non_ecrit.jugements.tsv, nonecrit-* = audit_banc.jugements.tsv, v2nonecrit-* = audit_banc2.jugements.tsv (§8.11),
# fd-* = lecture complète des « non écrit » restants de la base canonique6 (26 octobre 2026 dans la nuit, §8.15).
"""


def cle_du_fait(fait: dict) -> str:
    """La clé d'un fait de preuve : « sujet|relation|objet|titre ».

    Exemple : {"sujet": "Wunna", "relation": "award received", "objet": "Myanmar Motion Picture Academy Awards", "titre": "Wunna"} →
    « Wunna|award received|Myanmar Motion Picture Academy Awards|Wunna ».
    Ce qu'elle fait : joint les quatre champs ; le titre vide si le fait n'en a pas (un « écrit juste » n'a pas de phrase porteuse)."""
    return "|".join((fait.get("sujet", ""), fait.get("relation", ""), fait.get("objet", ""), fait.get("titre", "") or ""))


def cle_sans_titre(fait: dict) -> str:
    """« sujet|relation|objet » : le repli quand le titre ne correspond pas (2 faits sur 1 504 ont deux titres)."""
    return "|".join((fait.get("sujet", ""), fait.get("relation", ""), fait.get("objet", "")))


def charger_jugements(chemin: Path = JUGEMENTS) -> dict[str, dict]:
    """Les jugements du fichier `.tsv`, par clé : {clé: {"jugement": "oui", "justification": "…", "source": "fd-0042", …}}.

    Exemple : la ligne « Booker T	award received	WWE Hall of Fame	Booker T	oui	« inducted into the WWE Hall of Fame »	ne-000 »
    donne la clé « Booker T|award received|WWE Hall of Fame|Booker T ».
    Ce qu'elle fait : saute les lignes `#` ; refuse un jugement hors de oui / partiel / non et deux jugements différents pour la même clé
    (un fait jugé une fois garde son jugement : un doublon identique est toléré)."""
    jugements: dict[str, dict] = {}
    for numero, ligne in enumerate(Path(chemin).read_text(encoding="utf-8").splitlines(), 1):
        if not ligne.strip() or ligne.startswith("#"):
            continue
        champs = ligne.split("\t")
        if len(champs) != len(COLONNES):
            raise ValueError(f"{chemin}:{numero} : {len(champs)} colonnes au lieu de {len(COLONNES)}")
        d = dict(zip(COLONNES, champs))
        if d["jugement"] not in JUGEMENTS_ADMIS:
            raise ValueError(f"{chemin}:{numero} : jugement « {d['jugement']} »")
        cle = cle_du_fait(d)
        if cle in jugements and jugements[cle]["jugement"] != d["jugement"]:
            raise ValueError(f"{chemin}:{numero} : {cle} jugé deux fois différemment ({jugements[cle]['source']}, {d['source']})")
        jugements.setdefault(cle, d)
    return jugements


def jugement_du_fait(fait: dict, jugements: dict[str, dict], par_sans_titre: dict[str, dict] | None = None) -> dict | None:
    """Le jugement d'un fait : par sa clé complète, à défaut par « sujet|relation|objet » si un seul jugement porte ces trois noms."""
    j = jugements.get(cle_du_fait(fait))
    if j is None and par_sans_titre is not None:
        j = par_sans_titre.get(cle_sans_titre(fait))
    return j


def index_sans_titre(jugements: dict[str, dict]) -> dict[str, dict]:
    """{« sujet|relation|objet » : jugement} pour les trois noms qu'un seul jugement porte (le repli de `jugement_du_fait`)."""
    groupes: dict[str, list] = defaultdict(list)
    for j in jugements.values():
        groupes[cle_sans_titre(j)].append(j)
    return {k: v[0] for k, v in groupes.items() if len({x["jugement"] for x in v}) == 1}


def score_ingestion(faits: list[dict], jugements: dict[str, dict]) -> dict:
    """Le score d'ingestion exact sur les verdicts du banc (une ligne de `--faits` par fait de preuve).

    Exemple : 31 120 faits, écrit juste 28 331, écrit faux 687, absent 248, non écrit 1 854 dont oui 600, partiel 200, non 1 054, non jugé
    0 → dits clairement = 28 331 + 687 + 600 = 29 618, score 95,7 % ; avec partiels 29 818, score 95,0 %.
    Ce qu'elle fait : compte les verdicts ; pour chaque « non écrit », cherche son jugement (`jugement_du_fait`) ; rend les deux scores,
    leur borne basse si tous les non jugés étaient dits, et la table par relation (mêmes colonnes)."""
    par_sans_titre = index_sans_titre(jugements)
    total: Counter = Counter()
    par_relation: dict[str, Counter] = defaultdict(Counter)
    non_juges: list[str] = []
    for fait in faits:
        verdict = fait["verdict"]
        compteurs = (total, par_relation[fait["relation"]])
        cle = verdict
        if verdict == "non écrit":
            j = jugement_du_fait(fait, jugements, par_sans_titre)
            cle = f"non écrit · {j['jugement']}" if j else "non écrit · non jugé"
            if not j:
                non_juges.append(cle_du_fait(fait))
        for c in compteurs:
            c[cle] += 1
            c["faits"] += 1
    def scores(c: Counter) -> dict:
        juste, faux = c["écrit juste"], c["écrit faux"]
        dits = juste + faux + c["non écrit · oui"]
        avec_partiels = dits + c["non écrit · partiel"]
        non_juge = c["non écrit · non jugé"]
        return {"faits": c["faits"], "ecrit_juste": juste, "ecrit_faux": faux, "absent": c["absent des paragraphes"],
                "non_ecrit_oui": c["non écrit · oui"], "non_ecrit_partiel": c["non écrit · partiel"], "non_ecrit_non": c["non écrit · non"],
                "non_juge": non_juge, "dits": dits, "dits_avec_partiels": avec_partiels,
                "score_dits": round(juste / dits, 4) if dits else None,
                "score_avec_partiels": round(juste / avec_partiels, 4) if avec_partiels else None,
                "borne_basse_dits": round(juste / (dits + non_juge), 4) if dits + non_juge else None,
                "borne_basse_avec_partiels": round(juste / (avec_partiels + non_juge), 4) if avec_partiels + non_juge else None}
    return {**scores(total), "non_juges_exemples": sorted(set(non_juges))[:20],
            "par_relation": {r: scores(c) for r, c in sorted(par_relation.items(), key=lambda kv: -kv[1]["faits"])}}


def lisible_score(s: dict) -> list[str]:
    """Le texte du score d'ingestion exact (la section INGESTION EXACTE du `.txt` du banc)."""
    def p(x):
        return f"{x:.1%}" if isinstance(x, (int, float)) else "—"
    l = [f"INGESTION EXACTE, ASYMÉTRIQUE (PLAN §8.15 : écrit juste / faits que les paragraphes disent ; le « dit » n'est jugé que sur les "
         f"« non écrit », voir §8.17 pour le symétrique) : "
         f"dits clairement {s['ecrit_juste']:,} / {s['dits']:,} = {p(s['score_dits'])} · avec partiels {s['ecrit_juste']:,} / "
         f"{s['dits_avec_partiels']:,} = {p(s['score_avec_partiels'])}",
         f"  dénominateur = écrit juste {s['ecrit_juste']:,} + écrit faux {s['ecrit_faux']:,} + non écrit dit {s['non_ecrit_oui']:,} "
         f"(+ partiel {s['non_ecrit_partiel']:,}) ; hors : non écrit non dit {s['non_ecrit_non']:,}, absent {s['absent']:,} ; "
         f"non jugé {s['non_juge']:,}" + (f" (borne basse s'ils étaient tous dits : {p(s['borne_basse_dits'])} / {p(s['borne_basse_avec_partiels'])})"
                                           if s["non_juge"] else ""),
         f"  {'relation':<24} {'faits':>6} {'juste':>6} {'faux':>5} {'ne.oui':>6} {'ne.par':>6} {'ne.non':>6} {'n.jugé':>6} {'score':>7} {'+part.':>7}"]
    for r, c in s["par_relation"].items():
        l.append(f"  {r:<24} {c['faits']:>6,} {c['ecrit_juste']:>6,} {c['ecrit_faux']:>5,} {c['non_ecrit_oui']:>6,} {c['non_ecrit_partiel']:>6,} "
                 f"{c['non_ecrit_non']:>6,} {c['non_juge']:>6,} {p(c['score_dits']):>7} {p(c['score_avec_partiels']):>7}")
    return l


def lire_faits(chemin: Path) -> list[dict]:
    with open(chemin, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


# ── la consolidation des audits de §8.11 et les fiches à lire ──


def consolider_audits(faits_reference: list[dict], racine_mesures: Path = RACINE_POC / "mesures",
                      racine_data: Path = RACINE_POC / "data" / "mesures") -> list[dict]:
    """Les jugements des trois audits de §8.11 (« non écrit » seulement), au format du fichier, avec leur titre.

    Exemple : `ne-000	oui	« inducted into the WWE Hall of Fame »	Booker T	award received	WWE Hall of Fame	…` n'a pas de titre ; il
    est repris du fait « non écrit » de mêmes trois noms dans `faits_reference` (« Booker T ») — à défaut, le titre reste vide et le repli
    par trois noms de `jugement_du_fait` le retrouve.
    Ce qu'elle fait : lit les fiches (`audit_banc*.fiches.jsonl`, qui portent le titre) et les jugements `nonecrit-*`, `v2nonecrit-*`,
    puis `audit_non_ecrit.jugements.tsv` ; garde le premier jugement d'un fait."""
    titres: dict[str, set] = defaultdict(set)
    for fait in faits_reference:
        if fait.get("titre"):
            titres[cle_sans_titre(fait)].add(fait["titre"])
    fiches = {}
    for nom in ("audit_banc.fiches.jsonl", "audit_banc2.fiches.jsonl"):
        for d in lire_faits(racine_data / nom):
            fiches[d["id"]] = d
    sortie: dict[str, dict] = {}
    for nom in ("audit_banc.jugements.tsv", "audit_banc2.jugements.tsv"):
        for ligne in (racine_mesures / nom).read_text(encoding="utf-8").splitlines():
            if ligne.startswith("#") or not ligne.strip():
                continue
            ident, jugement, justification = (ligne.split("\t") + ["", ""])[:3]
            if "nonecrit" not in ident:
                continue
            f = fiches[ident]
            d = {"sujet": f["sujet"], "relation": f["relation"], "objet": f["objet"], "titre": f.get("titre", ""), "jugement": jugement,
                 "justification": justification, "source": ident}
            sortie.setdefault(cle_du_fait(d), d)
    for ligne in (racine_mesures / "audit_non_ecrit.jugements.tsv").read_text(encoding="utf-8").splitlines():
        if ligne.startswith("#") or not ligne.strip():
            continue
        champs = ligne.split("\t")
        ident, jugement, justification, sujet, relation, objet = champs[:6]
        candidats = sorted(titres.get(f"{sujet}|{relation}|{objet}", ()))
        d = {"sujet": sujet, "relation": relation, "objet": objet, "titre": candidats[0] if len(candidats) == 1 else "", "jugement": jugement,
             "justification": justification, "source": ident}
        if any(cle_sans_titre(x) == cle_sans_titre(d) for x in sortie.values()):
            continue
        sortie.setdefault(cle_du_fait(d), d)
    return list(sortie.values())


def ecrire_jugements(lignes: list[dict], chemin: Path = JUGEMENTS) -> None:
    """Écrit le fichier des jugements : l'en-tête, puis une ligne par fait (tabulations et retours à la ligne retirés des champs)."""
    with open(chemin, "w", encoding="utf-8") as f:
        f.write(ENTETE)
        f.write("# " + "\t".join(COLONNES) + "\n")
        for d in lignes:
            f.write("\t".join(str(d.get(c, "")).replace("\t", " ").replace("\n", " ") for c in COLONNES) + "\n")


def fiches_a_lire(faits: list[dict], jugements: dict[str, dict], questions: list[dict]) -> list[dict]:
    """Les « non écrit » sans jugement, un par clé, avec ce qu'il faut pour les lire : la phrase, son paragraphe, l'article du sujet.

    Exemple : (Wunna, award received, Myanmar Motion Picture Academy Awards) → la phrase « Maung Wunna was a two-time Myanmar Motion
    Picture Academy Awards-winning Burmese director and writer. », le paragraphe « Wunna » entier, la question.
    Ce qu'elle fait : parcourt les faits dans l'ordre ; pour la première occurrence d'une clé non jugée, joint le paragraphe du titre porteur
    et, s'il est autre, le paragraphe dont le titre est le sujet (c'est là que « He » renvoie au sujet)."""
    par_sans_titre = index_sans_titre(jugements)
    vues: set[str] = set()
    fiches = []
    for fait in faits:
        if fait["verdict"] != "non écrit" or jugement_du_fait(fait, jugements, par_sans_titre):
            continue
        cle = cle_du_fait(fait)
        if cle in vues:
            continue
        vues.add(cle)
        q = questions[fait["q"]]
        contexte = {t: " ".join(p.strip() for p in ps) for t, ps in q.get("context", [])}
        fiche = {k: fait.get(k, "") for k in ("sujet", "relation", "objet", "titre", "phrase", "lecture", "sous_cause")}
        fiche.update(question=q.get("question", ""), paragraphe=contexte.get(fait.get("titre", ""), ""))
        if fait.get("sujet") in contexte and fait["sujet"] != fait.get("titre"):
            fiche["paragraphe_du_sujet"] = contexte[fait["sujet"]]
        fiches.append(fiche)
    return fiches


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--faits", type=Path, default=RACINE_POC / "data" / "mesures" / "banc_extracteur.canonique6.faits.jsonl",
                   help="les verdicts du banc, un par ligne (`banc_extracteur.py --faits`)")
    p.add_argument("--jugements", type=Path, default=JUGEMENTS)
    p.add_argument("--jeu", type=Path, default=RACINE_POC / "data" / "jeux" / "2wiki" / "dev.json")
    p.add_argument("--fiches", type=Path, default=None, help="écrit les « non écrit » sans jugement à lire (JSONL), avec leur paragraphe")
    p.add_argument("--consolider", action="store_true", help="réécrit --jugements depuis les trois audits de §8.11 (à ne faire qu'une fois)")
    args = p.parse_args(argv)
    faits = lire_faits(args.faits)
    if args.consolider:
        lignes = consolider_audits(faits)
        ecrire_jugements(lignes, args.jugements)
        print(f"{len(lignes):,} jugements consolidés → {args.jugements}")
        return
    jugements = charger_jugements(args.jugements) if args.jugements.exists() else {}
    if args.fiches:
        questions = json.loads(args.jeu.read_text(encoding="utf-8"))
        fiches = fiches_a_lire(faits, jugements, questions)
        with open(args.fiches, "w", encoding="utf-8") as f:
            for fiche in fiches:
                f.write(json.dumps(fiche, ensure_ascii=False) + "\n")
        print(f"{len(fiches):,} fiches à lire → {args.fiches}")
        return
    print("\n".join(lisible_score(score_ingestion(faits, jugements))))


if __name__ == "__main__":
    main()
