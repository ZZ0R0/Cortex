#!/usr/bin/env python3
"""Les réussites et les échecs du marcheur par cas de figure, et les mauvais pas lus en face du chemin attendu (PLAN §8.5.6).

    .venv/bin/python poc/mesures/erreurs_marcheur.py --test poc/data/jeux/2wiki/dev.json.marcheur.verif2.test.jsonl \\
        --demos poc/data/jeux/2wiki/dev.json.marcheur.demos.2wiki-marcheur2.relations.guidees.jsonl --jeu poc/data/jeux/2wiki/dev.json

À quoi ça sert : savoir où le modèle pèche. Un cas de figure = le type de question de 2Wiki + la chaîne de relations que les preuves
demandent depuis l'entité (« compositional director → place of birth ») ; pour chaque cas : les questions, les justes, celles où la base
a un chemin (la borne), et le taux sur la borne (la part du possible que le modèle prend). Puis, pour les échecs avec chemin, le couple
(pas attendu → pas pris) au premier pas différent, compté, avec un exemple : c'est là qu'on lit si l'erreur est au modèle (un mauvais
rôle), à la démonstration (une coïncidence) ou à la base (le nœud atteint n'a pas la suite).

Exemple de sortie : « compositional director → place of birth | 170 | 77 | 99 | 78 % » puis « 11 →possession→ → enfant→pere(parent) :
Where was the father of Lord Patrick Crichton-Stuart born? ». Écrit `<test>.erreurs.md`.

Ce qu'il fait : lit le détail du test (`question`, `type`, `attendu`, `reponse`, `juste`, `marche`), les démonstrations (`entites`,
`demos`, `roles`, `finale`) et le jeu (`evidences`) ; la chaîne de preuves par `intellect.marcheur.chaine_de_preuves` ; les pas pris sont
relus dans le texte de la marche (« —rôle→ »).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE_POC))

from intellect.marcheur import chaine_de_preuves  # noqa: E402

DEUX = ("comparison", "bridge_comparison")


def pas_de_la_marche(marche: str) -> list[list[str]]:
    """Les rôles suivis par chaque marche, lus dans le texte « a —rôle→ b —rôle→ c ▪ ‖ … ⇒ … »."""
    return [re.findall(r" —(.+?)→ ", m.split(" ⇒ ")[0]) for m in marche.split(" ‖ ")]


def cas_de_figure(q: dict, d: dict | None) -> str:
    n_att = 2 if q["type"] in DEUX else 1
    ents = d["entites"][:n_att] if d else []
    chaines = sorted({" → ".join(r for r, _ in chaine_de_preuves(q, t)) for t, _ in ents}) or ["?"]
    if n_att == 2:
        tete = q["question"].split()[0].lower()
        genre = "oui/non" if tete in ("are", "do", "does", "were", "is", "was") else "lequel"
        return f"{q['type']} [{genre}] " + " ‖ ".join(chaines)
    return f"{q['type']} " + chaines[0]


def analyser(test: list[dict], demos: dict[str, dict], jeu: dict[str, dict]) -> tuple[list, Counter, dict]:
    par_cas: dict[str, dict] = defaultdict(lambda: {"total": 0, "justes": 0, "borne": 0, "ex_ko": []})
    paires: Counter = Counter()
    exemples: dict = {}
    for t in test:
        q, d = jeu[t["question"]], demos.get(t["question"])
        n_att = 2 if q["type"] in DEUX else 1
        borne = bool(d and all(x is not None for x in d["demos"][:n_att]) and (n_att == 1 or d.get("finale")))
        c = par_cas[cas_de_figure(q, d)]
        c["total"] += 1
        c["justes"] += int(bool(t["juste"]))
        c["borne"] += int(borne)
        if t["juste"]:
            continue
        if len(c["ex_ko"]) < 3:
            c["ex_ko"].append((t, borne, (d or {}).get("roles", [])[:n_att]))
        if not borne:
            continue
        for pris, attendu in zip(pas_de_la_marche(t["marche"]), d["roles"][:n_att]):
            att = (attendu or "").split(" · ") if attendu else []
            if not att or pris == att:
                continue
            i = next((k for k, (a, b) in enumerate(zip(att, pris)) if a != b), min(len(att), len(pris)))
            cle = (att[i] if i < len(att) else "(stop)", pris[i] if i < len(pris) else "(stop)")
            paires[cle] += 1
            exemples.setdefault(cle, t["question"])
            break
    lignes = sorted(par_cas.items(), key=lambda kv: -kv[1]["total"])
    return lignes, paires, exemples


def ecrire(lignes, paires, exemples, sortie: Path, titre: str) -> str:
    out = [f"# {titre}\n", "| cas de figure | questions | justes | taux | borne | taux sur la borne |", "|---|---|---|---|---|---|"]
    for m, c in lignes[:40]:
        out.append(f"| {m} | {c['total']} | {c['justes']} | {c['justes'] / c['total']:.0%} | {c['borne']} | {(c['justes'] / c['borne'] if c['borne'] else 0):.0%} |")
    out.append("\n## Les échecs avec chemin : (pas attendu → pas pris) au premier pas différent\n")
    for (a, p), n in paires.most_common(25):
        out.append(f"- {n:3} · `{a}` → `{p}` · ex : {exemples[(a, p)]}")
    out.append("\n## Les échecs lus un par un (3 par cas)\n")
    for m, c in lignes[:25]:
        if not c["ex_ko"]:
            continue
        out.append(f"### {m}  ({c['justes']}/{c['total']})")
        for t, borne, roles in c["ex_ko"]:
            out.append(f"- **{t['question']}** · attendu « {t['attendu']} » · obtenu « {t['reponse']} » · chemin existe : {'oui' if borne else 'non'}")
            out.append(f"  - marche : {t['marche']}")
            out.append(f"  - démonstration : {' ‖ '.join(r or '—' for r in roles)}")
        out.append("")
    texte = "\n".join(out)
    sortie.write_text(texte, encoding="utf-8")
    return texte


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--test", type=Path, required=True, help="le .test.jsonl écrit par entrainer_marcheur.py")
    p.add_argument("--demos", type=Path, required=True, help="le .demos.*.jsonl des démonstrations")
    p.add_argument("--jeu", type=Path, required=True, help="dev.json de 2Wiki (les preuves)")
    p.add_argument("--sortie", type=Path, default=None)
    args = p.parse_args(argv)
    test = [json.loads(l) for l in open(args.test, encoding="utf-8")]
    demos = {d["question"]: d for d in (json.loads(l) for l in open(args.demos, encoding="utf-8"))}
    jeu = {q["question"]: q for q in json.load(open(args.jeu, encoding="utf-8"))}
    lignes, paires, exemples = analyser(test, demos, jeu)
    justes = sum(1 for t in test if t["juste"])
    sortie = args.sortie or Path(str(args.test).replace(".jsonl", "") + ".erreurs.md")
    texte = ecrire(lignes, paires, exemples, sortie, f"Le marcheur sur {len(test):,} questions ({justes / max(1, len(test)):.1%} justes) : réussites et échecs par cas de figure")
    print("\n".join(texte.split("\n")[:30]))
    print(f"\n→ {sortie}")


if __name__ == "__main__":
    main()
