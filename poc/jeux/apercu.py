"""Pour un jeu de questions téléchargé : combien de questions ont pour réponse le titre exact d'un article de Wikipédia anglais.

À quoi ça sert : notre base (takalaya, remplie depuis Wikipédia anglais) répond par une entité, et une entité y est d'abord
un article, désigné par son titre. Si la réponse attendue d'une question est « Sunset Boulevard » et qu'un article s'appelle
« Sunset Boulevard », la base peut en théorie atteindre cette réponse par une entité-titre ; si la réponse attendue est
« 14 December 1972 UTC », aucun titre d'article ne la porte, et il faudra autre chose (une date, un nombre, une expression).
La part de questions dont au moins une réponse acceptée est un titre, c'est donc **le plafond** de ce que la base peut rendre
par un titre, jeu par jeu — pas ce qu'elle rend (PLAN-INTELLECT §3.5.1).

Exemple :
    .venv/bin/python poc/jeux/apercu.py nq-open triviaqa popqa
    nq-open        91 535 questions   réponse = titre exact : 31 % ; en ignorant la casse : 48 %
    …
    .venv/bin/python poc/jeux/apercu.py popqa --echantillon 10      → 10 questions tirées au sort (graine fixe) avec leurs réponses

Ce qu'il fait : charge les 6,4 M titres de `poc/data/corpus/wikipedia.titres.txt` dans un ensemble (lecture seule ; une
ligne = un titre, tel qu'il s'écrit : « Sunset Boulevard (film) », « Albedo ») et dans un second ensemble en minuscules ;
lit chaque jeu avec un lecteur propre à son format (un lecteur par jeu, dans `LECTEURS`, qui rend pour chaque question la
liste des réponses acceptées : la réponse principale et ses alias quand le jeu en donne) ; compte, par partage (train /
validation / test) et au total, les questions dont au moins une réponse acceptée est un titre, à la casse près puis en
ignorant la casse. Les réponses qui sont des identifiants (SimpleQuestions : `www.freebase.com/m/0f8l9c`) ne peuvent pas
être des titres : le script le dit et donne 0.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import sys
from collections.abc import Iterator
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # pour trouver telecharger, lancé d'où qu'on veuille
from telecharger import DOSSIER_PAR_DEFAUT  # noqa: E402

TITRES_PAR_DEFAUT = Path(__file__).resolve().parents[1] / "data" / "corpus" / "wikipedia.titres.txt"
PARTAGES = ("train", "validation", "valid", "dev", "test")  # « validation » avant « valid » : le premier qui apparaît dans le nom gagne
OUI_NON = {"yes", "no"}  # les réponses booléennes : « Yes » et « No » sont des titres d'articles, on ne les compte pas comme tels

# Une question lue : (partage, question, réponses acceptées).
Question = tuple[str, str, list[str]]


def partage_de(chemin: Path) -> str:
    """Le partage (train / validation / dev / test) lu dans le nom du fichier ; « tout » s'il n'en porte aucun.

    Exemple : `validation-00000-of-00001.parquet` → "validation" ; `musique_ans_v1.0_dev.jsonl` → "dev" ; `test.tsv` (PopQA,
    un seul fichier sans partage) → "test".
    """
    nom = chemin.name.lower()
    for p in PARTAGES:
        if p in nom:
            return p
    return "tout"


def lignes_parquet(chemin: Path, colonnes: list[str]) -> Iterator[dict]:
    """Les lignes d'un fichier parquet, colonne par colonne, sans charger les colonnes inutiles (le contexte de HotpotQA)."""
    import pyarrow.parquet as pq

    fichier = pq.ParquetFile(chemin)
    for lot in fichier.iter_batches(columns=colonnes, batch_size=4096):
        yield from lot.to_pylist()


def lire_nq_open(dossier: Path) -> Iterator[Question]:
    """NQ-open : `question`, `answer` (liste de réponses courtes, chacune acceptée).

    Exemple : ("validation", "who wrote he ain't heavy he's my brother lyrics", ["Bobby Scott", "Bob Russell"]).
    """
    for f in sorted(dossier.rglob("*.parquet")):
        for ligne in lignes_parquet(f, ["question", "answer"]):
            yield partage_de(f), ligne["question"], list(ligne["answer"])


def lire_triviaqa(dossier: Path) -> Iterator[Question]:
    """TriviaQA : `question`, `answer.value` et `answer.aliases` (tous acceptés).

    Exemple : ("validation", "What star sign is Jamie Lee Curtis?", ["Scorpio", "Skorpio", "Scorpio (disambiguation)"]).
    """
    for f in sorted(dossier.rglob("*.parquet")):
        for ligne in lignes_parquet(f, ["question", "answer"]):
            a = ligne["answer"]
            reponses = [a["value"]] + [x for x in a["aliases"] if x != a["value"]]
            # Le test officiel est sans réponse : le miroir HF y met « <unk> » partout.
            yield partage_de(f), ligne["question"], [r for r in reponses if r and r != "<unk>"]


def lire_popqa(dossier: Path) -> Iterator[Question]:
    """PopQA : `question`, `possible_answers` (une liste JSON dans une colonne TSV : libellé Wikidata + alias).

    Exemple : ("test", "What is George Rankin's occupation?", ["politician", "political leader", "political figure", …]).
    """
    for f in sorted(dossier.rglob("*.tsv")):
        with open(f, encoding="utf-8", newline="") as fh:
            for ligne in csv.DictReader(fh, delimiter="\t"):
                yield partage_de(f), ligne["question"], list(json.loads(ligne["possible_answers"]))


def lire_hotpotqa(dossier: Path) -> Iterator[Question]:
    """HotpotQA : `question`, `answer` (une seule chaîne, pas d'alias ; « yes » / « no » pour les comparaisons)."""
    for f in sorted(dossier.rglob("*.parquet")):
        for ligne in lignes_parquet(f, ["question", "answer"]):
            yield partage_de(f), ligne["question"], [ligne["answer"]]


def lire_musique(dossier: Path) -> Iterator[Question]:
    """MuSiQue : `question`, `answer`, `answer_aliases` (jsonl)."""
    for f in sorted(dossier.rglob("*.jsonl")):
        with open(f, encoding="utf-8") as fh:
            for brut in fh:
                if not brut.strip():
                    continue
                ligne = json.loads(brut)
                reponses = [ligne["answer"]] + [x for x in ligne.get("answer_aliases", []) if x != ligne["answer"]]
                yield partage_de(f), ligne["question"], reponses


def lire_webquestions(dossier: Path) -> Iterator[Question]:
    """WebQuestions : `question`, `answers` (liste de libellés Freebase ; plusieurs valeurs = une réponse à plusieurs éléments,
    pas des alias : on les accepte chacune, c'est l'usage pour ce jeu)."""
    for f in sorted(dossier.rglob("*.parquet")):
        for ligne in lignes_parquet(f, ["question", "answers"]):
            yield partage_de(f), ligne["question"], list(ligne["answers"])


def lire_simplequestions(dossier: Path) -> Iterator[Question]:
    """SimpleQuestions : fichiers `annotated_fb_data_*.txt`, colonnes sujet, relation, objet, question ; la réponse est l'objet,
    un identifiant Freebase (« www.freebase.com/m/0f8l9c »), jamais un titre."""
    for f in sorted(dossier.glob("annotated_fb_data_*.txt")):
        with open(f, encoding="utf-8") as fh:
            for brut in fh:
                champs = brut.rstrip("\n").split("\t")
                if len(champs) == 4:
                    yield partage_de(f), champs[3], [champs[2]]


def lire_2wiki(dossier: Path) -> Iterator[Question]:
    """2WikiMultihopQA : listes JSON `train.json`, `dev.json`, `test.json` ; `question`, `answer` (le test n'a pas de réponse)."""
    for nom in ("train.json", "dev.json", "test.json"):
        f = dossier / nom
        if not f.exists():
            continue
        with open(f, encoding="utf-8") as fh:
            for ligne in json.load(fh):
                reponse = ligne.get("answer") or ""
                yield partage_de(f), ligne["question"], [reponse] if reponse else []


LECTEURS = {
    "nq-open": lire_nq_open,
    "triviaqa": lire_triviaqa,
    "triviaqa-rc": lire_triviaqa,
    "popqa": lire_popqa,
    "hotpotqa": lire_hotpotqa,
    "musique": lire_musique,
    "webquestions": lire_webquestions,
    "simplequestions": lire_simplequestions,
    "2wiki": lire_2wiki,
}
REPONSES_IDENTIFIANTS = {"simplequestions"}  # les réponses sont des identifiants, pas du texte : la mesure vaut 0 par construction


def charger_titres(chemin: Path) -> tuple[set[str], set[str]]:
    """Les titres d'articles, un ensemble tel quel et un ensemble en minuscules (6,4 M lignes, ~1 Go de mémoire pour les deux).

    Exemple : la ligne « Sunset Boulevard (film) » entre telle quelle dans le premier, en « sunset boulevard (film) » dans le
    second. Les espaces de bord sont retirés ; les lignes vides ignorées.
    """
    exacts: set[str] = set()
    minuscules: set[str] = set()
    with open(chemin, encoding="utf-8") as fh:
        for ligne in fh:
            t = ligne.rstrip("\n").strip()
            if t:
                exacts.add(t)
                minuscules.add(t.lower())
    return exacts, minuscules


def mesurer(questions: Iterator[Question], exacts: set[str], minuscules: set[str]) -> dict[str, dict[str, int]]:
    """Compte par partage : les questions, celles qui ont au moins une réponse, celles dont la réponse est « yes » / « no »
    (comptées à part, jamais comme titres), celles dont une réponse est un titre exact, celles dont une réponse est un titre à la
    casse près.

    Exemple : {"validation": {"questions": 3610, "avec_reponse": 3610, "oui_non": 0, "titre_exact": 1120, "titre_casse": 1750}}.
    """
    comptes: dict[str, dict[str, int]] = {}
    for partage, _question, reponses in questions:
        c = comptes.setdefault(partage, {"questions": 0, "avec_reponse": 0, "oui_non": 0, "titre_exact": 0, "titre_casse": 0})
        c["questions"] += 1
        propres = [r.strip() for r in reponses if r and r.strip()]
        if not propres:
            continue
        c["avec_reponse"] += 1
        if all(r.lower() in OUI_NON for r in propres):
            c["oui_non"] += 1
            continue
        if any(r in exacts for r in propres):
            c["titre_exact"] += 1
        if any(r.lower() in minuscules for r in propres):
            c["titre_casse"] += 1
    return comptes


def total(comptes: dict[str, dict[str, int]]) -> dict[str, int]:
    """La somme des partages."""
    somme = {"questions": 0, "avec_reponse": 0, "oui_non": 0, "titre_exact": 0, "titre_casse": 0}
    for c in comptes.values():
        for k in somme:
            somme[k] += c[k]
    return somme


def pour_cent(n: int, d: int) -> str:
    return f"{100 * n / d:5.1f} %" if d else "    — "


def echantillon(questions: Iterator[Question], n: int, graine: int = 0) -> list[Question]:
    """`n` questions tirées au sort, à graine fixe, par échantillonnage en flux (une seule lecture, mémoire constante)."""
    alea = random.Random(graine)
    tirees: list[Question] = []
    for i, q in enumerate(questions):
        if i < n:
            tirees.append(q)
        else:
            j = alea.randrange(i + 1)
            if j < n:
                tirees[j] = q
    return tirees


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("noms", nargs="+", help=f"les jeux à mesurer : {', '.join(sorted(LECTEURS))}")
    p.add_argument("--dossier", type=Path, default=DOSSIER_PAR_DEFAUT, help="où sont les jeux (défaut : poc/data/jeux)")
    p.add_argument("--titres", type=Path, default=TITRES_PAR_DEFAUT, help="le fichier des titres, un par ligne")
    p.add_argument("--echantillon", type=int, default=0, help="afficher N questions tirées au sort (graine fixe), avec leurs réponses")
    p.add_argument("--sans-mesure", action="store_true", help="ne pas charger les titres (échantillon seulement)")
    args = p.parse_args(argv)
    inconnus = [n for n in args.noms if n not in LECTEURS]
    if inconnus:
        print(f"pas de lecteur pour : {', '.join(inconnus)} ; connus : {', '.join(sorted(LECTEURS))}")
        return 1
    if not args.sans_mesure:
        print(f"titres : {args.titres}", file=sys.stderr)
        exacts, minuscules = charger_titres(args.titres)
        print(f"         {len(exacts):,} titres chargés", file=sys.stderr)
    for nom in args.noms:
        dossier = args.dossier / nom
        if not (dossier / "MANIFEST.json").exists():
            print(f"{nom:<16} pas téléchargé ({dossier})")
            continue
        lire = LECTEURS[nom]
        if not args.sans_mesure:
            comptes = mesurer(lire(dossier), exacts, minuscules)
            t = total(comptes)
            print(f"{nom:<16} {t['questions']:>9,} questions  {t['avec_reponse']:>9,} avec réponse   "
                  f"yes/no : {t['oui_non']:>7,} ({pour_cent(t['oui_non'], t['avec_reponse'])})   "
                  f"réponse = titre exact : {t['titre_exact']:>8,} ({pour_cent(t['titre_exact'], t['avec_reponse'])})   "
                  f"à la casse près : {t['titre_casse']:>8,} ({pour_cent(t['titre_casse'], t['avec_reponse'])})")
            for partage in sorted(comptes, key=lambda s: PARTAGES.index(s) if s in PARTAGES else 9):
                c = comptes[partage]
                print(f"    {partage:<12} {c['questions']:>9,} questions  {c['avec_reponse']:>9,} avec réponse   "
                      f"         {c['oui_non']:>7,} ({pour_cent(c['oui_non'], c['avec_reponse'])})   "
                      f"{c['titre_exact']:>8,} ({pour_cent(c['titre_exact'], c['avec_reponse'])})   "
                      f"{c['titre_casse']:>8,} ({pour_cent(c['titre_casse'], c['avec_reponse'])})")
            if nom in REPONSES_IDENTIFIANTS:
                print("    (les réponses de ce jeu sont des identifiants Freebase, pas du texte : la part est 0 par construction)")
        if args.echantillon:
            print(f"    — {args.echantillon} questions de {nom}, tirées au sort :")
            for partage, question, reponses in echantillon(lire(dossier), args.echantillon):
                print(f"    [{partage}] {question}")
                print(f"        → {' | '.join(reponses) if reponses else '(pas de réponse)'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
