#!/usr/bin/env python3
"""Le journal de la chaîne : une ligne de chiffres par commit (PLAN-INTELLECT §8.1.3).

    .venv/bin/python poc/mesures/tableau.py --base 2wiki-contextes \\
        --couverture poc/data/takalaya/2wiki-contextes.couverture.json \\
        --compose poc/data/jeux/2wiki/dev.json.compose.2wiki-contextes.jsonl \\
        --banc poc/data/mesures/banc_extracteur.json \\
        --marcheur poc/data/jeux/2wiki/dev.json.marcheur.guidees.json --note "banc de l'extracteur"
    .venv/bin/python poc/mesures/tableau.py --afficher

À quoi ça sert : les chiffres de la chaîne (couverture de la base, répondeur composé, banc de l'extracteur, marcheur) sont écrits par quatre
scripts dans quatre fichiers, et chaque campagne les cite de mémoire. Cette commande lit les rapports qui existent et ajoute UNE ligne JSON à
`poc/data/mesures/journal.jsonl` : la date, le commit git, la base, et les chiffres — on relit l'évolution ligne par ligne, et plus aucun
chiffre n'est rapporté sans sa ligne. `--afficher` imprime les dix dernières lignes en table.

Ce qu'une ligne contient (chaque champ `null` si le rapport n'a pas été donné) :
- `couverture` : le taux total de triplets couverts et le taux par relation principale (`RELATIONS_PRINCIPALES`), lus dans le `.json` de
  `couverture.py` ;
- `compose` : questions, justes, fausses, taux, lus dans le `.jsonl` de `compose.py` (une ligne par question, champ `juste`) ;
- `banc` : le taux « écrit juste » total et par relation principale, et le taux strict « juste et lu » (la valeur la plus comptée est la
  bonne : colonne `lu✓`), et le score d'ingestion exact (écrit juste / faits que les paragraphes disent, colonne `ingé.`, PLAN §8.15),
  lus dans le `.json` de `banc_extracteur.py` ;
- `marcheur` : exact, fondées, borne, précision quand il répond, refus et refus justifiés, éditabilité (« 93/100 »), lus dans le `.json`
  du marcheur (`test`, `editabilite`).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
import sys
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE_POC))

JOURNAL = RACINE_POC / "data" / "mesures" / "journal.jsonl"
RELATIONS_PRINCIPALES = ("director", "date of birth", "father", "date of death", "publication date", "country of citizenship",
                         "place of birth", "spouse", "mother", "place of death")


def commit_git(racine: Path | None = None) -> str:
    """Le commit court du dépôt (« ba742e4 »), ou « ? » hors d'un dépôt git."""
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=str(racine or RACINE_POC), capture_output=True, text=True,
                              check=True).stdout.strip()
    except (subprocess.CalledProcessError, OSError):
        return "?"


def lire_couverture(chemin: Path) -> dict:
    """{"totale": 0.764, "par_relation": {"director": 0.80, …}} depuis le rapport de `couverture.py`."""
    r = json.loads(Path(chemin).read_text(encoding="utf-8"))
    par_relation = {rel: round(c.get("couverts", 0) / c["total"], 4) for rel, c in r.get("par_relation", {}).items()
                    if rel in RELATIONS_PRINCIPALES and c.get("total")}
    return {"totale": r.get("couverture_triplets"), "triplets": r.get("triplets"), "par_relation": par_relation}


def lire_compose(chemin: Path) -> dict:
    """{"questions": 12576, "justes": 4302, "fausses": 8274, "taux": 0.342} depuis le `.jsonl` de `compose.py`."""
    questions = justes = 0
    with open(chemin, encoding="utf-8") as f:
        for ligne in f:
            if not ligne.strip():
                continue
            questions += 1
            justes += bool(json.loads(ligne).get("juste"))
    return {"questions": questions, "justes": justes, "fausses": questions - justes, "taux": round(justes / questions, 4) if questions else None}


def lire_banc(chemin: Path) -> dict:
    """{"ecrit_juste": 0.714, "par_relation": {"director": 0.78, …}, "non_ecrit": …, "ecrit_faux": …, "absent": …} depuis `banc_extracteur.json`."""
    r = json.loads(Path(chemin).read_text(encoding="utf-8"))
    taux = r.get("taux", {})
    return {"faits": r.get("faits"), "ecrit_juste": taux.get("écrit juste"), "ecrit_faux": taux.get("écrit faux"), "non_ecrit": taux.get("non écrit"),
            "absent": taux.get("absent des paragraphes"),
            # le verdict strict (26 octobre 2026) : la valeur la plus comptée est la bonne (`banc_extracteur.lecture_stricte`)
            "juste_et_lu": r.get("taux_strict"),
            # le score d'ingestion exact (PLAN §8.15) : écrit juste / faits dits, avec et sans les « partiel » ; non jugés à part
            "ingestion_dits": (r.get("ingestion_exacte") or {}).get("score_dits"),
            "ingestion_avec_partiels": (r.get("ingestion_exacte") or {}).get("score_avec_partiels"),
            "ingestion_non_juges": (r.get("ingestion_exacte") or {}).get("non_juge"),
            "strict_par_relation": {rel: round(c.get("juste et lu", 0) / c["total"], 4) for rel, c in r.get("par_relation", {}).items()
                                    if rel in RELATIONS_PRINCIPALES and c.get("total") and "juste et lu" in c},
            "par_relation": {rel: round(c["écrit juste"] / c["total"], 4) for rel, c in r.get("par_relation", {}).items()
                             if rel in RELATIONS_PRINCIPALES and c.get("total")}}


def lire_marcheur(chemin: Path) -> dict:
    """Les chiffres du test du marcheur : exact (`marcheur`), fondées, borne, précision quand il répond, refus, refus justifiés, éditabilité."""
    r = json.loads(Path(chemin).read_text(encoding="utf-8"))
    t = r.get("test") or {}
    e = r.get("editabilite") or {}
    return {"questions": t.get("questions"), "exact": t.get("marcheur"), "fondees": t.get("fondees"), "borne": t.get("borne"),
            "precision_repondu": t.get("precision_repondu"), "refus": t.get("refus"), "refus_justifies": t.get("refus_justifies"),
            "editabilite": f"{e['suivent']}/{e['total']}" if e.get("total") else None}


def ligne_du_jour(base: str, couverture: Path | None = None, compose: Path | None = None, banc: Path | None = None, marcheur: Path | None = None,
                  note: str = "", racine_git: Path | None = None) -> dict:
    """La ligne JSON : date, commit, base, et les quatre blocs (null quand le rapport n'est pas donné)."""
    return {"date": dt.datetime.now().isoformat(timespec="minutes"), "commit": commit_git(racine_git), "base": base, "note": note,
            "couverture": lire_couverture(couverture) if couverture else None,
            "compose": lire_compose(compose) if compose else None,
            "banc": lire_banc(banc) if banc else None,
            "marcheur": lire_marcheur(marcheur) if marcheur else None,
            "rapports": {k: str(v) for k, v in (("couverture", couverture), ("compose", compose), ("banc", banc), ("marcheur", marcheur)) if v}}


def ajouter_ligne(ligne: dict, journal: Path = JOURNAL) -> None:
    journal.parent.mkdir(parents=True, exist_ok=True)
    with open(journal, "a", encoding="utf-8") as f:
        f.write(json.dumps(ligne, ensure_ascii=False) + "\n")


def pct(x) -> str:
    return f"{x:.1%}" if isinstance(x, (int, float)) else "—"


def afficher(journal: Path = JOURNAL, n: int = 10) -> str:
    """Les `n` dernières lignes du journal en table : date, commit, base, couverture, compose, banc, marcheur (exact, fondées, borne, précision
    quand il répond, refus justifiés / refus, éditabilité), note."""
    if not Path(journal).exists():
        return f"(aucun journal : {journal})"
    lignes = [json.loads(l) for l in Path(journal).read_text(encoding="utf-8").splitlines() if l.strip()][-n:]
    entete = f"{'date':<16} {'commit':<8} {'base':<18} {'couv.':>6} {'compose':>8} {'banc✓':>6} {'lu✓':>6} {'ingé.':>6} {'exact':>6} {'fond.':>6} {'borne':>6} {'préc.':>6} {'refus':>9} {'édit.':>7}  note"
    out = [entete, "-" * len(entete)]
    for l in lignes:
        c, k, b, m = l.get("couverture") or {}, l.get("compose") or {}, l.get("banc") or {}, l.get("marcheur") or {}
        refus = f"{m['refus_justifies']}/{m['refus']}" if m.get("refus") is not None and m.get("refus_justifies") is not None else "—"
        out.append(f"{l['date'][:16]:<16} {l['commit']:<8} {l['base'][:18]:<18} {pct(c.get('totale')):>6} {pct(k.get('taux')):>8} {pct(b.get('ecrit_juste')):>6} {pct(b.get('juste_et_lu')):>6} {pct(b.get('ingestion_dits')):>6} "
                   f"{pct(m.get('exact')):>6} {pct(m.get('fondees')):>6} {pct(m.get('borne')):>6} {pct(m.get('precision_repondu')):>6} {refus:>9} "
                   f"{m.get('editabilite') or '—':>7}  {l.get('note', '')[:40]}")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--base", default="", help="le nom de la base mesurée (« 2wiki-contextes »)")
    p.add_argument("--couverture", type=Path, default=None, help="le .json de couverture.py")
    p.add_argument("--compose", type=Path, default=None, help="le .jsonl de compose.py")
    p.add_argument("--banc", type=Path, default=None, help="le .json de banc_extracteur.py")
    p.add_argument("--marcheur", type=Path, default=None, help="le .json du marcheur")
    p.add_argument("--note", default="", help="ce qui a changé depuis la ligne précédente")
    p.add_argument("--journal", type=Path, default=JOURNAL)
    p.add_argument("--afficher", action="store_true", help="imprimer les 10 dernières lignes, sans en ajouter")
    args = p.parse_args(argv)
    if args.afficher:
        print(afficher(args.journal))
        return
    if not (args.couverture or args.compose or args.banc or args.marcheur):
        p.error("donner au moins un rapport (--couverture, --compose, --banc, --marcheur), ou --afficher")
    ligne = ligne_du_jour(args.base, args.couverture, args.compose, args.banc, args.marcheur, args.note)
    ajouter_ligne(ligne, args.journal)
    print(json.dumps(ligne, ensure_ascii=False, indent=1))
    print(afficher(args.journal, 3))


if __name__ == "__main__":
    main()
