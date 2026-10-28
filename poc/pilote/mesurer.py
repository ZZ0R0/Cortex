#!/usr/bin/env python3
"""Les mesures du pilote sur le dev de 2Wiki, avec le juge du modèle d'interaction actuel (PLAN-REFLEXION §9 ; PLAN-AGENT §9.2, §9.6).

    cd poc && ../.venv/bin/python pilote/mesurer.py modele --modele data/modeles/pilote-5m.pt --nom 5m
    cd poc && ../.venv/bin/python pilote/mesurer.py editabilite --modele data/modeles/pilote-5m.pt --nom 5m
    cd poc && ../.venv/bin/python pilote/mesurer.py temoin            # jetons et pas du modèle actuel v3, depuis ses sorties
    cd poc && ../.venv/bin/python pilote/mesurer.py politique         # la politique écrite rejouée en actions pointées (le plafond)

À quoi ça sert : comparer le pilote au modèle actuel (v3) sur exactement les mêmes questions, avec exactement le même juge :
`mesures.interaction_mesurer.mesurer_modele` (la boucle, le jugement `juger`, la relecture de fidélité) puis `resumer` (exact, exact sur
chemin, refus justifiés / injustifiés, précision quand il répond, dev.sachable, test du marcheur) ; `editabilite` (100 faits changés dans
une copie en mémoire de la base, mêmes questions reposées, sans réentraînement). En plus : par question, les décisions du réseau, les
sorties de la phrase, les éléments lus, le temps.

La base du dev est lue par `takalaya.Archive.open` (sans copie) ; l'éditabilité seule charge la base (`Takalaya.load`, une copie) parce
qu'elle la modifie. Sorties : `data/mesures/pilote.<nom>.jsonl`, `pilote.<nom>.editabilite.jsonl`, `pilote.mesures.json` / `.txt`.
"""

from __future__ import annotations

import argparse
import gzip
import json
import re
import statistics
import sys
import time
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from mesures.interaction_mesurer import (BASE_CANONIQUE, DOSSIER_2WIKI, DOSSIER_MESURES, ORACLE, charger_oracle,  # noqa: E402
                                         editabilite, juger, mesurer_modele, resumer)

CORPUS = RACINE_POC / "data" / "corpus" / "2wiki-contextes"
RESUME = DOSSIER_MESURES / "pilote.mesures.json"


def ecrire(cle: str, valeurs: dict) -> None:
    tout = json.loads(RESUME.read_text(encoding="utf-8")) if RESUME.exists() else {}
    tout[cle] = valeurs
    RESUME.write_text(json.dumps(tout, indent=1, ensure_ascii=False), encoding="utf-8")
    lignes = []
    for c, v in tout.items():
        lignes.append(f"== {c}")
        for sous, x in v.items():
            if isinstance(x, dict) and "exact" in x:
                lignes.append(f"  {sous} : exact {x['exact']} / {x['questions']} ({x['exact_%']} %) · chemin {x['base_a_le_chemin']}, exact "
                              f"{x['exact_sur_chemin']} ({x['exact_sur_chemin_%']} %) · refus {x['refus']} (justifiés {x['refus_justifies']}, "
                              f"injustifiés {x['refus_injustifies']}) · précision {x['precision_quand_il_repond_%']} % · mot hors des faits "
                              f"{x.get('mots_hors_des_faits_%')} % · requêtes {x.get('requetes_par_question')}, mal formées "
                              f"{x.get('requetes_mal_formees')}")
            elif not isinstance(x, dict):
                lignes.append(f"  {sous} : {x}")
            else:
                lignes.append(f"  {sous} : {json.dumps(x, ensure_ascii=False)}")
    RESUME.with_suffix(".txt").write_text("\n".join(lignes) + "\n", encoding="utf-8")


def sans_pas_sautes(appels: list) -> list[str]:
    """Les requêtes d'une trajectoire de référence sans celles que le masque saute (résultat vide ou erreur)."""
    return [q for q, r in appels if r != "none" and not r.startswith("error")]


def comparer_a_la_reference(lignes: list[dict], oracle: dict) -> dict:
    """Combien de conversations font exactement les requêtes de la politique écrite (pas sautés retirés), et la même phrase."""
    memes, meme_phrase, autres = 0, 0, 0
    for l in lignes:
        t = oracle.get(l["question"], {})
        if not t.get("appels"):
            continue
        if [q for q, _ in l["appels"]] == sans_pas_sautes(t["appels"]):
            memes += 1
            meme_phrase += l["phrase"] == t["say"]
        else:
            autres += 1
    return {"mêmes requêtes": memes, "mêmes requêtes et même phrase": meme_phrase, "autres requêtes": autres}


def statistiques(lignes: list[dict]) -> dict:
    def moyenne(cle):
        return round(statistics.fmean(l[cle] for l in lignes), 2)
    return {"décisions du réseau par question (actions + fin)": moyenne("decisions"),
            "sorties de la phrase par question": moyenne("sorties_phrase"),
            "pas du réseau par question (décisions + phrase)": round(statistics.fmean(l["decisions"] + l["sorties_phrase"] for l in lignes), 2),
            "éléments lus par question (longueur de la séquence finale)": moyenne("elements"),
            "requêtes par question": moyenne("requetes"),
            "temps par question (ms)": round(1000 * statistics.fmean(l["secondes"] for l in lignes), 2),
            "actions mal formées": sum(l["mal_formees"] for l in lignes)}


def mesurer(args) -> None:
    import torch
    from pilote.demonstrations import executeur_sur_archive
    from pilote.pilote import Pilote
    questions = json.load(open(DOSSIER_2WIKI / "dev.json", encoding="utf-8"))
    if args.limite:
        questions = questions[:args.limite]
    ex = executeur_sur_archive(args.base, CORPUS, natures=args.natures)
    if args.appareil == "cuda":
        torch.cuda.set_per_process_memory_fraction(args.fraction)
    pilote = Pilote.charger(args.modele, args.appareil)
    t0 = time.time()
    convs: dict = {}

    class Enregistreur:                        # l'interface que `mesurer_modele` appelle, en gardant les conversations du pilote
        def repondre(self, qs, executeur, prefixes=None, lot=256, progres=None):
            cs = pilote.repondre(qs, executeur, lot=args.lot, progres=progres)
            for q, c in zip(qs, cs):
                convs[q] = c
            return cs
    lignes = mesurer_modele(questions, Enregistreur(), ex, lot=args.lot)
    duree = time.time() - t0
    for l in lignes:
        c = convs[l["question"]]
        l.update(decisions=c.decisions, sorties_phrase=c.sorties_phrase, elements=c.elements, secondes=c.secondes, fin=c.fin,
                 actions=c.actions)
    with open(DOSSIER_MESURES / f"pilote.{args.nom}.jsonl", "w", encoding="utf-8") as f:
        for l in lignes:
            f.write(json.dumps(l, ensure_ascii=False) + "\n")
    oracle = charger_oracle(args.oracle)
    valeurs = resumer(f"pilote:{args.nom}", lignes, oracle)
    sauve = torch.load(str(args.modele), map_location="cpu", weights_only=False)
    valeurs["modèle"] = {"taille": sauve["taille"], "paramètres": sauve["parametres"], "époque gardée": sauve["epoque"],
                         "config": sauve["config"]}
    valeurs["coût"] = {**statistiques(lignes), "durée totale (s), mesure comprise": round(duree)}
    valeurs["comparé à la politique écrite"] = comparer_a_la_reference(lignes, oracle)
    ecrire(f"pilote:{args.nom}", valeurs)
    print(json.dumps({k: v for k, v in valeurs.items() if k in ("dev entier", "coût", "modèle", "comparé à la politique écrite")},
                     indent=1, ensure_ascii=False))


def mesurer_editabilite(args) -> None:
    import torch
    from intellect.requetes import charger_executeur
    from pilote.pilote import Pilote
    lignes = [json.loads(x) for x in open(DOSSIER_MESURES / f"pilote.{args.nom}.jsonl", encoding="utf-8")]
    _, ex = charger_executeur(args.base, CORPUS, graphies=args.base.with_suffix(".graphies.json"))   # une copie en mémoire, modifiée
    if args.appareil == "cuda":
        torch.cuda.set_per_process_memory_fraction(args.fraction)
    pilote = Pilote.charger(args.modele, args.appareil)
    resultat = editabilite(lignes, pilote, ex, args.nombre)
    with open(DOSSIER_MESURES / f"pilote.{args.nom}.editabilite.jsonl", "w", encoding="utf-8") as f:
        for c in resultat["exemples"]:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    resume = {k: v for k, v in resultat.items() if k != "exemples"}
    ecrire(f"éditabilité · pilote:{args.nom}", resume)
    print(json.dumps(resume, indent=1, ensure_ascii=False))


def mesurer_temoin(args) -> None:
    """Les jetons et les pas du modèle actuel v3, relus dans ses sorties (`interaction.v3.jsonl`) avec son tokeniseur : jetons lus (le
    flux entier), jetons écrits (requêtes et phrase : un pas du réseau chacun), requêtes."""
    from intellect.interaction_modele import charger_tokeniseur
    tok = charger_tokeniseur()
    lignes = [json.loads(x) for x in open(DOSSIER_MESURES / f"interaction.{args.nom_temoin}.jsonl", encoding="utf-8")]
    lus, ecrits = [], []
    for l in lignes:
        texte = l.get("texte") or ""
        lus.append(len(tok.encode(texte).ids))
        n = 0
        for m in re.finditer(r"<q>(.*?)</q>|<say>(.*?)</say>", texte):
            n += len(tok.encode(m.group(0)).ids)
        ecrits.append(n)
    valeurs = {"jetons lus par question (flux entier)": round(statistics.fmean(lus), 2),
               "jetons écrits par question (= pas du réseau)": round(statistics.fmean(ecrits), 2),
               "requêtes par question": round(statistics.fmean(l["requetes"] for l in lignes), 2),
               "requêtes mal formées": sum(l.get("mal_formees", 0) for l in lignes), "questions": len(lignes)}
    ecrire(f"témoin · interaction:{args.nom_temoin} (coût)", valeurs)
    print(json.dumps(valeurs, indent=1, ensure_ascii=False))


def mesurer_politique(args) -> None:
    """La politique écrite rejouée en actions pointées (les démonstrations du dev, `data/jeux/pilote/dev.*.pkl`) et sa phrase rendue
    depuis les pointeurs, jugée : le plafond de l'imitation dans le monde du pilote (comparer à la « politique écrite » du §9.6)."""
    import glob
    import pickle
    from pilote.demonstrations import executeur_sur_archive
    from pilote.etat import Action, Disponibles, Etat
    from pilote.jetons import charger
    from pilote.pilote import rendre_phrase
    ex = executeur_sur_archive(args.base, CORPUS)
    tok = charger(RACINE_POC / "data" / "modeles" / "pilote.tokeniseur.json")
    dispo = Disponibles(ex)
    recs = []
    for chemin in sorted(glob.glob(str(RACINE_POC / "data" / "jeux" / "pilote" / "v2" / "dev.*.pkl"))):
        recs += pickle.load(open(chemin, "rb"))
    par_question = {r["question"]: r for r in recs}
    questions = json.load(open(DOSSIER_2WIKI / "dev.json", encoding="utf-8"))
    lignes = []
    for q in questions:
        r = par_question.get(q["question"])
        phrase = ""
        if r is not None:
            e = Etat(r["question"], ex, tok, dispo)
            for (s, a, b, rel, debut, fin, *_r) in r["decisions"][:-1]:
                e.jouer(Action(s, a, b, rel, (debut, fin) if debut >= 0 else None))
            phrase = rendre_phrase(e, r["say"], tok)
        lignes.append({"question": q["question"], "type": q["type"], "attendu": q["answer"], "phrase": phrase})
    for l in lignes:
        l.update(juger(l["question"], l["type"], l["attendu"], l["phrase"]))
    valeurs = resumer("politique pointée", lignes, charger_oracle(ORACLE))
    valeurs = {k: v for k, v in valeurs.items() if k in ("dev entier", "dev.sachable")}
    ecrire("politique écrite rejouée en actions pointées (plafond)", valeurs)
    print(json.dumps(valeurs["dev entier"], indent=1, ensure_ascii=False))


def mesurer_egalites_du_pilote(args) -> None:
    """Les 1 008 questions du dev dont la trajectoire de référence du monde A finit sur une égalité (deux valeurs au même compte en tête) :
    ce que le pilote en fait (répondues, justes, refusées), et sur celles que la politique du monde B départage par la nature des valeurs
    (même compte que `interaction_mesurer.mesurer_egalites`, sur les réponses `pilote.<nom>.jsonl`)."""
    from collections import Counter
    from mesures.interaction_mesurer import juger as juger_
    oracle_a, oracle_b = charger_oracle(ORACLE), charger_oracle(args.oracle_b)
    lignes = {json.loads(x)["question"]: json.loads(x) for x in open(DOSSIER_MESURES / f"pilote.{args.nom}.jsonl", encoding="utf-8")}
    egalites = [q for q, t in oracle_a.items() if t.get("issue") == "egalite" and q in lignes]
    for q in egalites:
        lignes[q].update(juger_(q, lignes[q]["type"], lignes[q]["attendu"], lignes[q]["phrase"]))
    issue = lambda q: "refus" if lignes[q]["refus"] else "juste" if lignes[q]["exact"] else "faux"  # noqa: E731
    pilote = Counter(issue(q) for q in egalites)
    departagees = [q for q in egalites if oracle_b.get(q, {}).get("departages")]
    resume = {"égalités du monde A": len(egalites),
              "pilote": {"répondues": pilote["juste"] + pilote["faux"], "justes": pilote["juste"], "fausses": pilote["faux"], "refus": pilote["refus"]},
              "politique du monde B": {"départagées": len(departagees), **dict(Counter(oracle_b.get(q, {}).get("issue", "?") for q in egalites))},
              "pilote sur les départagées": dict(Counter(issue(q) for q in departagees))}
    ecrire(f"égalités · pilote:{args.nom}", resume)
    print(json.dumps(resume, indent=1, ensure_ascii=False))


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sous = p.add_subparsers(dest="commande", required=True)
    for nom in ("modele", "editabilite"):
        m = sous.add_parser(nom)
        m.add_argument("--modele", type=Path, required=True)
        m.add_argument("--nom", required=True)
        m.add_argument("--base", type=Path, default=BASE_CANONIQUE)
        m.add_argument("--appareil", default="cuda")
        m.add_argument("--fraction", type=float, default=0.3)
        m.add_argument("--lot", type=int, default=128)
        m.add_argument("--limite", type=int, default=None)
        m.add_argument("--nombre", type=int, default=100)
        m.add_argument("--natures", action="store_true", help="monde B des égalités : la nature des valeurs de follow")
        m.add_argument("--oracle", type=Path, default=ORACLE, help="monde B : data/jeux/interaction/dev.oracle.mondeB.jsonl.gz")
    t = sous.add_parser("temoin")
    t.add_argument("--nom-temoin", default="v3")
    po = sous.add_parser("politique")
    po.add_argument("--base", type=Path, default=BASE_CANONIQUE)
    eg = sous.add_parser("egalites")
    eg.add_argument("--nom", required=True)
    eg.add_argument("--oracle-b", type=Path, default=RACINE_POC / "data" / "jeux" / "interaction" / "dev.oracle.mondeB.jsonl.gz")
    args = p.parse_args(argv)
    {"egalites": mesurer_egalites_du_pilote, "modele": mesurer, "editabilite": mesurer_editabilite, "temoin": mesurer_temoin, "politique": mesurer_politique}[args.commande](args)


if __name__ == "__main__":
    main()
