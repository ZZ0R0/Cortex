#!/usr/bin/env python3
"""Les mesures du pilote sur le dev de 2Wiki, avec le juge du modèle d'interaction actuel (PLAN-REFLEXION §9 ; PLAN-AGENT §9.2, §9.6).

    cd poc && ../.venv/bin/python pilote/mesurer.py modele --modele data/modeles/pilote-5m.pt --nom 5m
    cd poc && ../.venv/bin/python pilote/mesurer.py editabilite --modele data/modeles/pilote-5m.pt --nom 5m
    cd poc && ../.venv/bin/python pilote/mesurer.py temoin            # jetons et pas du modèle actuel v3, depuis ses sorties
    cd poc && ../.venv/bin/python pilote/mesurer.py politique         # la politique écrite rejouée en actions pointées (le plafond)
    cd poc && ../.venv/bin/python pilote/mesurer.py conversations --modele data/modeles/pilote-calques-1m.pt --nom calques-1m
    cd poc && ../.venv/bin/python pilote/mesurer.py code --modele data/modeles/pilote-calques-1m.pt --nom calques-1m
    cd poc && ../.venv/bin/python pilote/mesurer.py dialogues --modele data/modeles/pilote-calques-1m.pt --nom calques-1m
    cd poc && ../.venv/bin/python pilote/mesurer.py provenance --nom calques-1m      # les 100 fiches à lire (test de fin (c) du plan 2)
    cd poc && ../.venv/bin/python pilote/mesurer.py relire-dialogues --nom generique-1m   # sans table : faits relus avec les noms de la table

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
            if isinstance(x, dict) and "exact" in x and "base_a_le_chemin" in x:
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
    ex = executeur_sur_archive(args.base, CORPUS, natures=args.natures, generique=args.generique)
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
    # une copie en mémoire, modifiée ; `--natures` : le monde B (le genre de chaque valeur, que le pilote du monde B lit)
    _, ex = charger_executeur(args.base, CORPUS, graphies=args.base.with_suffix(".graphies.json"), natures=args.natures)
    if args.generique:
        # §16 : la prose sans la table ; le dernier fait lu est une sortie générique, changée par `changer_valeur_generique`
        import mesures.interaction_mesurer as im
        from pilote.sorties import ExecuteurGenerique
        titres = Path(f"{CORPUS}.titres.txt").read_text(encoding="utf-8").splitlines()
        ex = ExecuteurGenerique(ex.base, ex.graphies, titres=titres, natures=args.natures)
        changer_table = im.changer_valeur
        im.changer_valeur = lambda e, sujet, relation, a, b: (changer_table if relation in im_relations() else changer_valeur_generique)(
            e, sujet, relation, a, b)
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


def im_relations():
    from intellect.requetes import RELATIONS_TAKALAYA
    return RELATIONS_TAKALAYA


def changer_valeur_generique(ex, sujet: int, sortie: str, ancienne: int, nouvelle: int) -> int:
    """§16 : `interaction_mesurer.changer_valeur` pour une sortie générique de la prose — le lien `sortie` du sujet (un rôle de lien), ou
    chaque composé `tête{rôle du sujet: sujet, autre: ancienne}` (`tête/rôle/autre`), qui porte `ancienne` (ou une graphie regroupée avec
    elle) est remis à 0 et réécrit vers `nouvelle` avec le même compte. Seul le sujet est touché : sans la table, le pilote ne lit que lui.
    Exemple : (Xawery Żuławski, « parent/enfant/mere », małgorzata braunek, maria strzelecka) → `parent{enfant: xawery żuławski, mere:
    małgorzata braunek}` à 0, `parent{enfant: xawery żuławski, mere: maria strzelecka}` au même compte."""
    b, so = ex.base, ex.sorties
    vieilles = {c for c in so.valeurs_brutes(sujet).get(sortie, {}) if c == ancienne or ex.meme_valeur(c, ancienne)}
    morceaux = sortie.split("/")
    changes = 0
    if len(morceaux) == 1:
        for r, cible, n in list(b.links_typed(sujet)):
            if n > 0 and cible in vieilles and so.nom_du_role(r) == sortie:
                b.replace(sujet, r, cible, 0)
                b.accumulate(sujet, r, nouvelle, n)
                changes += 1
    else:
        tete, mien, autre = morceaux
        for ev in list(b.occurrences_all(sujet)):
            compte = b.compound_count(ev) or 0
            if not b.is_compound(ev) or compte <= 0 or (b.name(b.head(ev)) or "") != tete:
                continue
            parties = list(b.parts(ev))
            if not any(p == sujet and so.nom_du_role(r) == mien for r, p in parties):
                continue
            if not any(p in vieilles and so.nom_du_role(r) == autre for r, p in parties):
                continue
            nouvelles = [(r, nouvelle if (p in vieilles and so.nom_du_role(r) == autre) else p) for r, p in parties]
            b.set_compound_count(ev, 0)
            b.compound(b.head(ev), nouvelles, compte)
            changes += 1
    ex.oublier()
    return changes


def relation_de_la_table(sortie: str) -> str:
    """Pour MESURER seulement (§16) : le nom de la relation de la table qu'une sortie générique porte — la première relation dont elle est
    une sortie stricte, sinon une sortie de la carte ; une sortie hors de toute carte garde son nom. Exemple : « direct/patient/agent » →
    « director » ; « parent/enfant/pere » → « father ». La relecture des phrases (`interaction_verifier`) compte les mots de relation de la
    phrase (« director ») contre les relations des faits lus : avec les noms des sorties, chaque « director » d'une phrase juste était compté
    « relation répétée »."""
    from intellect.requetes import RELATIONS
    from pilote.sorties import CARTES, STRICTES
    return next((r for r in RELATIONS if sortie in STRICTES[r]), None) or next((r for r in RELATIONS if sortie in CARTES[r]), sortie)


def relire_avec_les_relations_de_la_table(args) -> None:
    """La relecture de fidélité (mots hors des faits, défauts d'écriture) d'un pilote sans table refaite avec, pour chaque fait lu, le nom
    de la relation de la table que sa sortie porte (`relation_de_la_table`) ; l'exactitude n'est pas touchée. Réécrit
    `pilote.<nom>.jsonl` et la clé `pilote:<nom>` (les chiffres d'avant gardés sous « relecture avec les noms des sorties »)."""
    from mesures.interaction_mesurer import relire
    chemin = DOSSIER_MESURES / f"pilote.{args.nom}.jsonl"
    lignes = [json.loads(x) for x in open(chemin, encoding="utf-8")]
    for l in lignes:
        l["faits"] = [[a, relation_de_la_table(r), b] for a, r, b in l.get("faits") or []]
    relire(lignes)
    with open(chemin, "w", encoding="utf-8") as f:
        for l in lignes:
            f.write(json.dumps(l, ensure_ascii=False) + "\n")
    tout = json.loads(RESUME.read_text(encoding="utf-8"))
    avant = tout[f"pilote:{args.nom}"]
    valeurs = resumer(f"pilote:{args.nom}", lignes, charger_oracle(args.oracle))
    garde = {k: avant[k] for k in avant if k not in valeurs}
    garde["relecture avec les noms des sorties (artefact, avant)"] = {k: avant["dev entier"].get(k) for k in
                                                                      ("mots_hors_des_faits_%", "defaut_ecriture_%", "invention_%")}
    ecrire(f"pilote:{args.nom}", {**valeurs, **garde})
    print(json.dumps({k: valeurs["dev entier"].get(k) for k in ("exact", "mots_hors_des_faits_%", "defaut_ecriture_%", "invention_%")},
                     ensure_ascii=False))


def relire_les_dialogues_avec_les_relations_de_la_table(args) -> None:
    """La même relecture pour les dialogues (§16.9) : les faits lus des deux tours (`faits` de `pilote.<nom>.dialogues.jsonl`) renommés par
    `relation_de_la_table`, la relecture refaite (`relire`) et le second tour résumé à nouveau (`resumer_lignes`, l'oracle de chaque
    dialogue étant son issue de référence, comme `interaction_mesurer.mesurer_dialogues`). L'exactitude n'est pas touchée. Exemple : le
    fait lu « Xawery Żuławski | parent/enfant/mere | Małgorzata Braunek » est relu « … | mother | … » ; la phrase « Xawery Żuławski's mother
    is Małgorzata Braunek. » n'est plus comptée « fait relu absent des faits » ni « relation répétée : mother ». Réécrit le fichier et la
    clé `dialogues · pilote:<nom>` (les chiffres d'avant gardés sous « relecture avec les noms des sorties »)."""
    from mesures.interaction_mesurer import relire, resumer_lignes
    chemin = DOSSIER_MESURES / f"pilote.{args.nom}.dialogues.jsonl"
    lignes = [json.loads(x) for x in open(chemin, encoding="utf-8")]
    for l in lignes:
        l["faits"] = [[a, relation_de_la_table(r), b] for a, r, b in l.get("faits") or []]
    relire(lignes)
    with open(chemin, "w", encoding="utf-8") as f:
        for l in lignes:
            f.write(json.dumps(l, ensure_ascii=False, default=str) + "\n")
    tout = json.loads(RESUME.read_text(encoding="utf-8"))
    cle = f"dialogues · pilote:{args.nom}"
    avant = tout[cle]
    oracle = {l["question"]: {"issue": l["issue_reference"]} for l in lignes}
    tour2 = resumer_lignes(lignes, oracle)
    champs = ("exact", "mots_hors_des_faits_%", "regles_v2_%", "fait_relu_%", "invention_%", "defaut_ecriture_%")
    valeurs = {**avant, "tour 2": tour2,
               "relecture avec les noms des sorties (artefact, avant)": {k: avant["tour 2"].get(k) for k in champs}}
    ecrire(cle, valeurs)
    print(json.dumps({"avant": valeurs["relecture avec les noms des sorties (artefact, avant)"],
                      "après": {k: tour2.get(k) for k in champs}}, ensure_ascii=False))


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
    ex = executeur_sur_archive(args.base, CORPUS, natures=args.natures, generique=args.generique)
    tok = charger(RACINE_POC / "data" / "modeles" / "pilote.tokeniseur.json")
    dispo = ex.sorties if args.generique else Disponibles(ex)
    recs = []
    for chemin in sorted(glob.glob(str(args.demonstrations))):
        recs += pickle.load(open(chemin, "rb"))
    par_question = {r["question"]: r for r in recs}
    questions = json.load(open(DOSSIER_2WIKI / "dev.json", encoding="utf-8"))
    lignes = []
    for q in questions:
        r = par_question.get(q["question"])
        phrase = ""
        if r is not None:
            e = Etat(r["question"], ex, tok, dispo, ()) if args.generique else Etat(r["question"], ex, tok, dispo)
            for (s, a, b, rel, debut, fin, *_r) in r["decisions"][:-1]:
                e.jouer(Action(s, a, b, rel, (debut, fin) if debut >= 0 else None))
            phrase = rendre_phrase(e, r["say"], tok)
        lignes.append({"question": q["question"], "type": q["type"], "attendu": q["answer"], "phrase": phrase})
    for l in lignes:
        l.update(juger(l["question"], l["type"], l["attendu"], l["phrase"]))
    valeurs = resumer("politique pointée", lignes, charger_oracle(args.oracle))
    valeurs = {k: v for k, v in valeurs.items() if k in ("dev entier", "dev.sachable")}
    ecrire(args.cle or "politique écrite rejouée en actions pointées (plafond)", valeurs)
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


# ═══════════════ plan 2 (PLAN-REFLEXION §5, §14) : les conversations, les questions à deux calques, les dialogues, la provenance ═══════════════

JEUX_DU_PLAN2 = RACINE_POC / "data" / "jeux" / "calques"
BASE_A_CALQUES = RACINE_POC / "data" / "calques" / "code-et-tests.rkyv"


def _pilote(args):
    import torch
    from pilote.pilote import Pilote
    if args.appareil == "cuda":
        torch.cuda.set_per_process_memory_fraction(args.fraction)
    return Pilote.charger(args.modele, args.appareil)


def _ecrire_lignes(chemin: Path, lignes: list[dict]) -> None:
    with open(chemin, "w", encoding="utf-8") as f:
        for l in lignes:
            f.write(json.dumps(l, ensure_ascii=False, default=str) + "\n")


def mesurer_conversations_du_pilote(args) -> None:
    """Le test de fin (b) : les 500 conversations de 20 tours du dev, chaque tour posé au pilote dans son propre état (rien du texte des
    tours précédents) ; la conversation rangée dans takalaya entre les tours ; le juge `interaction_mesurer.mesurer_conversations`."""
    from mesures.interaction_mesurer import mesurer_conversations
    from pilote.demonstrations import executeur_sur_archive
    pilote = _pilote(args)
    ex = executeur_sur_archive(args.base, CORPUS, natures=True, plan2=True, generique=args.generique)
    t0 = time.time()
    lignes, resume = mesurer_conversations(pilote, ex, args.jeu or JEUX_DU_PLAN2 / "dev.conversations.plan2.jsonl.gz", args.limite, lot=args.lot)
    resume["durée (s)"] = round(time.time() - t0)
    resume["tours où recall a pointé un fait"] = sum(any(q.startswith("recall") for q, _ in l["appels"]) for l in lignes)
    _ecrire_lignes(DOSSIER_MESURES / f"pilote.{args.nom}.conversations.jsonl", lignes)
    ecrire(f"conversations · pilote:{args.nom}", resume)
    print(json.dumps(resume, indent=1, ensure_ascii=False))


def mesurer_code_du_pilote(args) -> None:
    """Le test de fin (a) : les questions à deux calques (et celles à un calque) du dev et du test, sur la base du code et des résultats ;
    le juge `interaction_mesurer.mesurer_code`."""
    from mesures.interaction_mesurer import mesurer_code
    pilote = _pilote(args)
    lignes, resume = [], {}
    for jeu in (JEUX_DU_PLAN2 / f"code.{p}.jsonl.gz" for p in ("dev", "test")):
        l, r = mesurer_code(pilote, jeu, args.base_code, lot=args.lot)
        lignes += l
        resume[jeu.name] = r
    deux = [l for l in lignes if l["famille"] in ("couvre", "verdicts")]
    resume["deux calques, dev + test"] = {"questions": len(deux), "exactes": sum(l["exact"] for l in deux)}
    _ecrire_lignes(DOSSIER_MESURES / f"pilote.{args.nom}.code.jsonl", lignes)
    ecrire(f"deux calques · pilote:{args.nom}", resume)
    print(json.dumps(resume, indent=1, ensure_ascii=False))


def mesurer_dialogues_du_pilote(args) -> None:
    """Les dialogues à deux tours du dev : le second tour relit le premier dans le calque de la conversation (`interaction_mesurer.
    mesurer_dialogues`, `plan2`)."""
    from mesures.interaction_mesurer import mesurer_dialogues
    from pilote.demonstrations import executeur_sur_archive
    pilote = _pilote(args)
    ex = executeur_sur_archive(args.base, CORPUS, natures=True, plan2=True, generique=args.generique)
    lignes, resume = mesurer_dialogues(pilote, ex, args.jeu or JEUX_DU_PLAN2 / "dev.dialogues.plan2.jsonl.gz", args.limite, lot=args.lot)
    _ecrire_lignes(DOSSIER_MESURES / f"pilote.{args.nom}.dialogues.jsonl", lignes)
    ecrire(f"dialogues · pilote:{args.nom}", resume)
    print(json.dumps(resume, indent=1, ensure_ascii=False))


def fiches_de_provenance(args) -> None:
    """Le test de fin (c) : 100 réponses tirées (graine 5) comme pour le modèle texte (`mesures/plan2_provenance.py`, même découpe : 30 tours
    finals, 20 autres tours des conversations, 25 seconds tours de dialogue, 25 questions à deux calques), en .tsv à lire et juger à la
    main : `poc/mesures/pilote-<nom>.provenance.jugements.tsv`."""
    import random
    from mesures.plan2_provenance import COLONNES, fiche_code, fiche_dialogue, fiche_finale, lignes_qui_portent, lire
    h = random.Random(args.graine)
    conv = lire(DOSSIER_MESURES / f"pilote.{args.nom}.conversations.jsonl")
    dial = lire(DOSSIER_MESURES / f"pilote.{args.nom}.dialogues.jsonl")
    code = lire(DOSSIER_MESURES / f"pilote.{args.nom}.code.jsonl")
    finals = [l for l in conv if l["sorte"] == "final"]
    autres = [l for l in conv if l["sorte"] in ("dialogue2", "simple") and not l.get("refus")]
    choix = [("final", l) for l in h.sample(finals, min(30, len(finals)))]
    choix += [("conversation:" + l["sorte"], l) for l in h.sample(autres, min(20, len(autres)))]
    choix += [("dialogue2", l) for l in h.sample([l for l in dial if not l.get("refus")], min(25, len(dial)))]
    code = [l for l in code if l["famille"] in ("couvre", "verdicts")]
    choix += [("code", l) for l in h.sample(code, min(25, len(code)))]
    lignes = ["\t".join(COLONNES)]
    for n, (sorte, l) in enumerate(choix, 1):
        if sorte == "final":
            voulu, verdict = fiche_finale(l)
            question = l["question"]
        elif sorte == "dialogue2":
            voulu, verdict = fiche_dialogue(l, 2)
            question = l["question_tour2"]
        elif sorte == "conversation:dialogue2":
            voulu, verdict = fiche_dialogue(l, l["tour"])
            question = l["question"]
        elif sorte == "code":
            voulu, verdict = fiche_code(l)
            question = l["question"]
        else:
            voulu, verdict = "[2wiki] (les valeurs lues par follow dans la base)", "juste" if l.get("exact") else "à lire"
            question = l["question"]
        lus = " | ".join(f"{q} → {r}" for q, r in l["appels"]) if sorte == "code" else \
            (" | ".join(lignes_qui_portent(l["phrase"], l["appels"])) or "(aucune ligne lue ne porte une valeur de la phrase)")
        champs = [str(n), sorte, question, l["phrase"], lus, voulu, verdict, "", ""]
        lignes.append("\t".join(c.replace("\t", " ").replace("\n", " ") for c in champs))
    sortie = RACINE_POC / "mesures" / f"pilote-{args.nom}.provenance.jugements.tsv"
    sortie.write_text("\n".join(lignes) + "\n", encoding="utf-8")
    print(f"{len(choix)} fiches → {sortie}")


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
        m.add_argument("--generique", action="store_true", help="§16 : la prose sans la table (un pilote entraîné `--sans-table`)")
        m.add_argument("--oracle", type=Path, default=ORACLE, help="monde B : data/jeux/interaction/dev.oracle.mondeB.jsonl.gz")
    t = sous.add_parser("temoin")
    t.add_argument("--nom-temoin", default="v3")
    po = sous.add_parser("politique")
    po.add_argument("--base", type=Path, default=BASE_CANONIQUE)
    po.add_argument("--demonstrations", default=str(RACINE_POC / "data" / "jeux" / "pilote" / "v2" / "dev.*.pkl"))
    po.add_argument("--generique", action="store_true")
    po.add_argument("--natures", action="store_true")
    po.add_argument("--oracle", type=Path, default=ORACLE)
    po.add_argument("--cle", default=None)
    for nom in ("conversations", "code", "dialogues"):
        m = sous.add_parser(nom)
        m.add_argument("--modele", type=Path, required=True)
        m.add_argument("--nom", required=True)
        m.add_argument("--base", type=Path, default=BASE_CANONIQUE)
        m.add_argument("--base-code", type=Path, default=BASE_A_CALQUES)
        m.add_argument("--generique", action="store_true", help="§16 : la prose sans la table (un pilote entraîné `--sans-table`)")
        m.add_argument("--jeu", type=Path, default=None)
        m.add_argument("--appareil", default="cuda")
        m.add_argument("--fraction", type=float, default=0.4)
        m.add_argument("--lot", type=int, default=128)
        m.add_argument("--limite", type=int, default=None)
    pv = sous.add_parser("provenance")
    pv.add_argument("--nom", required=True)
    pv.add_argument("--graine", type=int, default=5)
    rl = sous.add_parser("relire")
    rl.add_argument("--nom", required=True)
    rl.add_argument("--oracle", type=Path, default=RACINE_POC / "data" / "jeux" / "interaction" / "dev.oracle.mondeB.jsonl.gz")
    rd = sous.add_parser("relire-dialogues")
    rd.add_argument("--nom", required=True)
    eg = sous.add_parser("egalites")
    eg.add_argument("--nom", required=True)
    eg.add_argument("--oracle-b", type=Path, default=RACINE_POC / "data" / "jeux" / "interaction" / "dev.oracle.mondeB.jsonl.gz")
    args = p.parse_args(argv)
    {"egalites": mesurer_egalites_du_pilote, "modele": mesurer, "editabilite": mesurer_editabilite, "temoin": mesurer_temoin,
     "politique": mesurer_politique, "conversations": mesurer_conversations_du_pilote, "code": mesurer_code_du_pilote,
     "dialogues": mesurer_dialogues_du_pilote, "provenance": fiches_de_provenance,
     "relire": relire_avec_les_relations_de_la_table,
     "relire-dialogues": relire_les_dialogues_avec_les_relations_de_la_table}[args.commande](args)


if __name__ == "__main__":
    main()
