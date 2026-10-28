#!/usr/bin/env python3
"""Les mesures du modèle d'interaction et de ses témoins sur le dev de 2Wiki (PLAN-AGENT §9 ; protocole de PLAN-INTELLECT §8.5.1).

    cd poc && ../.venv/bin/python mesures/interaction_mesurer.py temoin --systeme compose
    cd poc && ../.venv/bin/python mesures/interaction_mesurer.py temoin --systeme marcheur --modele data/jeux/2wiki/dev.json.marcheur.temoin-canonique.pt
    cd poc && ../.venv/bin/python mesures/interaction_mesurer.py resumer

À quoi ça sert : comparer, avec le même juge, trois façons de répondre aux 12 576 questions du dev de 2Wiki sur la base canonique
(`2wiki-contextes.rkyv`) :
- **compose + interface v2** : le programme écrit à la main (`compose.py`, chemin « director puis mother » écrit par nous ; il lit aussi les
  titres des paragraphes de contexte de 2Wiki pour choisir l'entité) ; sa trace mise en phrase par l'interface générative v2 ;
- **marcheur + interface v2** : le marcheur appris (`marcheur.py`, réseau à pointeur, faisceau 8, vérificateur et refus), entraîné sur 70 %
  du dev (le partage par crc32 de `marcheur.partage`) ; sa marche mise en phrase par l'interface v2 ;
- **le modèle d'interaction** (`interaction_modele.py`) : un seul réseau qui écrit ses requêtes, lit les résultats et écrit la phrase,
  entraîné sur le train de 2Wiki seulement.

**Le juge, le même pour les trois** (`juger`), appliqué à la phrase rendue :
- *refus* : la phrase dit « I don't know » (seule ou après « but ») ;
- *exact* : une question fermée (« yes » / « no ») — la phrase commence par la bonne ; une comparaison dont la réponse est une entité —
  la proposition de décision (avant le premier « : ») écrit la réponse ; sinon — la phrase écrit tous les mots porteurs de la réponse du
  jeu, ou la même date (`interface_mesurer.contient_reponse`) ; et jamais un refus ;
- *« la base a le chemin »* : la trajectoire de référence (`interaction_trajectoires.py` sur le dev, la politique écrite avec les relations
  des preuves) finit sur la bonne réponse (issue `juste`) ; un refus est *justifié* quand elle finit en `manque` (un fait n'est pas en base)
  ou `egalite` (deux valeurs à égalité de compte), *injustifié* sinon ;
- *fidélité* : la relecture de l'interface v2 (`interface_verifier.Verificateur`) avec pour entrée les faits que le système a lus : une
  phrase avec au moins un nom, une date, un nombre hors des faits, ou un fait relu que les faits ne portent pas, est une invention.

Trois sous-ensembles : `dev.sachable.json` (8 947 questions dont tous les faits sont en base, justes et lus), le dev entier (12 576), et
le test du marcheur (les 2 474 questions de `marcheur.au_test`, jamais vues par lui).

Sorties : `poc/data/mesures/interaction.<systeme>.jsonl` (une ligne par question : la phrase, les faits, le jugement) et
`interaction.mesures.json` / `.txt` (le résumé).
"""

from __future__ import annotations

import os

# OpenBLAS lance 64 fils par processus, qui attendent en tournant (second audit d'optimisation §1.8) : un seul fil de calcul numérique,
# fixé avant le premier import de numpy (ce programme ne fait pas de gros calcul numpy sur le processeur)
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import argparse
import gzip
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

DOSSIER_MESURES = RACINE_POC / "data" / "mesures"
DOSSIER_2WIKI = RACINE_POC / "data" / "jeux" / "2wiki"
BASE_CANONIQUE = RACINE_POC / "data" / "takalaya" / "2wiki-contextes.rkyv"
ORACLE = RACINE_POC / "data" / "jeux" / "interaction" / "dev.oracle.jsonl.gz"
RESUME = DOSSIER_MESURES / "interaction.mesures.json"
REFUS = re.compile(r"\bi don'?t know\b", re.I)


def est_refus(phrase: str) -> bool:
    """« I don't know who … » ou « The director of X is Y, but I don't know where Y was born. » → vrai."""
    return bool(REFUS.search(phrase or ""))


def juger(question: str, type_question: str, attendu: str, phrase: str) -> dict:
    """Le jugement d'une phrase de réponse (voir le docstring du module) : {exact, refus}. Exemple : (« Which film came out first, Blind
    Shaft or The Mask Of Fu Manchu? », « comparison », « The Mask Of Fu Manchu », « The Mask of Fu Manchu came out first: Blind Shaft was
    released in 2003 and The Mask of Fu Manchu was released in 1932. ») → {exact: True, refus: False}."""
    from intellect.interface_jeu import cle
    from mesures.interface_mesurer import contient_reponse
    refus = est_refus(phrase)
    if refus or not phrase:
        return {"exact": False, "refus": refus}
    if cle(attendu) in ("yes", "no"):
        return {"exact": cle(phrase).startswith(cle(attendu)), "refus": False}
    # la réponse du jeu avec ou sans sa parenthèse finale (« Femme Like U (Donne-Moi Ton Corps) » : le titre de l'article ; la base écrit
    # « Femme Like U »), comme `marcheur.finale_attendue`
    formes = [attendu] + ([re.sub(r"\s*\([^)]*\)\s*$", "", attendu)] if re.search(r"\)\s*$", attendu) else [])
    if type_question in ("comparison", "bridge_comparison") and ":" in phrase:
        return {"exact": any(contient_reponse(phrase.split(":", 1)[0], f) for f in formes), "refus": False}
    return {"exact": any(contient_reponse(phrase, f) for f in formes), "refus": False}


def charger_oracle(chemin: Path = ORACLE) -> dict[str, dict]:
    """question → la trajectoire de référence du dev (son issue : juste / faux / manque / egalite / hors_politique)."""
    with gzip.open(chemin, "rt", encoding="utf-8") as f:
        return {t["question"]: t for t in map(json.loads, f)}


def resumer_lignes(lignes: list[dict], oracle: dict[str, dict]) -> dict:
    """Les chiffres d'un système sur un ensemble de questions : exact sur toutes ; exact sur celles dont la base a le chemin ; refus
    justifiés / injustifiés ; précision quand il répond ; invention ; requêtes (pour le modèle d'interaction)."""
    n = len(lignes)
    if not n:
        return {}
    chemin = [l for l in lignes if oracle.get(l["question"], {}).get("issue") == "juste"]
    refus = [l for l in lignes if l["refus"]]
    justifies = [l for l in refus if oracle.get(l["question"], {}).get("issue") in ("manque", "egalite")]
    repondus = [l for l in lignes if not l["refus"]]
    sortie = {"questions": n, "exact": sum(l["exact"] for l in lignes), "exact_%": round(100 * sum(l["exact"] for l in lignes) / n, 1),
              "base_a_le_chemin": len(chemin), "exact_sur_chemin": sum(l["exact"] for l in chemin),
              "exact_sur_chemin_%": round(100 * sum(l["exact"] for l in chemin) / max(1, len(chemin)), 1),
              "refus": len(refus), "refus_justifies": len(justifies), "refus_injustifies": len(refus) - len(justifies),
              "refus_possibles": sum(oracle.get(l["question"], {}).get("issue") in ("manque", "egalite") for l in lignes),
              "repondus": len(repondus), "precision_quand_il_repond_%": round(100 * sum(l["exact"] for l in repondus) / max(1, len(repondus)), 1),
              "mots_hors_des_faits_%": round(100 * sum(bool(l.get("mots_hors_des_faits")) for l in lignes) / n, 2),
              "regles_v2_%": round(100 * sum(bool(l.get("regles_v2")) for l in lignes) / n, 2),
              "fait_relu_%": round(100 * sum(bool(l.get("fait_relu")) for l in lignes) / n, 2),
              "invention_%": round(100 * sum(bool(l.get("invention")) for l in lignes) / n, 2),
              "defaut_ecriture_%": round(100 * sum(bool(l.get("defauts")) for l in lignes) / n, 2)}
    if any("requetes" in l for l in lignes):
        sortie["requetes_par_question"] = round(sum(l.get("requetes", 0) for l in lignes) / n, 2)
        sortie["requetes_mal_formees"] = sum(l.get("mal_formees", 0) for l in lignes)
        sortie["questions_avec_requete_mal_formee"] = sum(bool(l.get("mal_formees")) for l in lignes)
    if any("source" in l for l in lignes):
        sortie["sources"] = dict(Counter(l.get("source") for l in lignes))
    par_type = {}
    for t in sorted({l["type"] for l in lignes}):
        lt = [l for l in lignes if l["type"] == t]
        par_type[t] = {"questions": len(lt), "exact_%": round(100 * sum(l["exact"] for l in lt) / len(lt), 1),
                       "refus": sum(l["refus"] for l in lt)}
    sortie["par_type"] = par_type
    return sortie


def resumer(systeme: str, lignes: list[dict], oracle: dict[str, dict]) -> dict:
    """Les trois sous-ensembles : dev.sachable, dev entier, test du marcheur."""
    from intellect.marcheur import au_test
    sachables = {q["question"] for q in json.load(open(DOSSIER_2WIKI / "dev.sachable.json", encoding="utf-8"))}
    return {"dev.sachable": resumer_lignes([l for l in lignes if l["question"] in sachables], oracle),
            "dev entier": resumer_lignes(lignes, oracle),
            "test du marcheur (2 474)": resumer_lignes([l for l in lignes if au_test(l["question"])], oracle),
            "test du marcheur ∩ sachable": resumer_lignes([l for l in lignes if au_test(l["question"]) and l["question"] in sachables], oracle)}


def ecrire_resume(cle: str, valeurs: dict) -> None:
    tout = json.loads(RESUME.read_text(encoding="utf-8")) if RESUME.exists() else {}
    tout[cle] = valeurs
    RESUME.write_text(json.dumps(tout, indent=1, ensure_ascii=False), encoding="utf-8")
    lignes = []
    for c, v in tout.items():
        lignes.append(f"== {c}")
        for sous, chiffres in v.items():
            if not isinstance(chiffres, dict) or "exact" not in chiffres or "base_a_le_chemin" not in chiffres:
                continue                     # (les résumés du plan 2 — conversations, deux calques — n'ont pas cette forme)
            lignes.append(f"  {sous} : exact {chiffres['exact']} / {chiffres['questions']} ({chiffres['exact_%']} %) · base a le chemin "
                          f"{chiffres['base_a_le_chemin']}, exact {chiffres['exact_sur_chemin']} ({chiffres['exact_sur_chemin_%']} %) · refus "
                          f"{chiffres['refus']} (justifiés {chiffres['refus_justifies']}, injustifiés {chiffres['refus_injustifies']}, possibles "
                          f"{chiffres['refus_possibles']}) · précision quand il répond {chiffres['precision_quand_il_repond_%']} % · mot hors des faits "
                          f"{chiffres.get('mots_hors_des_faits_%')} % · règles v2 {chiffres.get('regles_v2_%')} % · fait relu hors des faits "
                          f"{chiffres.get('fait_relu_%')} %" + (f" · requêtes {chiffres['requetes_par_question']} / question, mal formées "
                                                             f"{chiffres['requetes_mal_formees']}" if "requetes_par_question" in chiffres else ""))
    RESUME.with_suffix(".txt").write_text("\n".join(lignes) + "\n", encoding="utf-8")


def phrases_par_l_interface(demandes: list[dict], lot: int = 512) -> list[dict]:
    """Les demandes {question, faits, reponse, type} mises en phrase par l'interface v2, en lots ; rend {phrase, source, verifiee,
    invention, defauts}."""
    from intellect.interface_generative import mettre_en_phrases
    sortie = []
    t0 = time.time()
    for k in range(0, len(demandes), lot):
        for r in mettre_en_phrases(demandes[k:k + lot]):
            ligne = {"phrase": r["phrase"], "source": r["source"], "verifiee": r["verifiee"], "faits": r["faits"]}
            noter_relecture(ligne, r["relecture"])
            sortie.append(ligne)
        print(f"  interface : {min(k + lot, len(demandes)):,} / {len(demandes):,} · {time.time() - t0:.0f} s", flush=True)
    return sortie


def temoin_compose(questions: list[dict], base) -> list[dict]:
    """compose.py sur chaque question (avec les titres du contexte, comme `compose.py --jeu`), puis l'interface v2."""
    from intellect.compose import RepondeurCompose, meme_reponse
    from intellect.interface_generative import faits_de_trace, textes_de_question
    rep = RepondeurCompose(base)
    traces, demandes = [], []
    t0 = time.time()
    for q in questions:
        rep.titres_contexte, rep.question_en_cours = [t for t, _ in q.get("context", [])], q["question"]
        r = rep.repondre(q["question"])
        traces.append(r)
        faits, reponse = faits_de_trace(r, textes_de_question(q))
        demandes.append({"question": q["question"], "faits": faits, "reponse": reponse, "type": q["type"],
                         "juste_natif": meme_reponse(r["reponse"], q["answer"], base)})
    print(f"compose : {len(questions):,} questions en {time.time() - t0:.0f} s", flush=True)
    phrases = phrases_par_l_interface(demandes)
    return [{"question": q["question"], "type": q["type"], "attendu": q["answer"], "reponse_systeme": t.get("reponse"),
             "juste_natif": d["juste_natif"], **p} for q, t, d, p in zip(questions, traces, demandes, phrases)]


def temoin_marcheur(questions: list[dict], chemin_base: Path, chemin_modele: Path) -> list[dict]:
    """Le marcheur (départ sur la question seule, faisceau et refus du modèle sauvé), puis l'interface v2 ; un refus du marcheur est
    rendu sans fait (« I don't know … »)."""
    import torch
    from intellect.entrainer_marcheur import juste_avec_alias
    from intellect.interface_generative import faits_du_marcheur, textes_de_question
    from intellect.marcheur import Depart, charger
    base, graphe, enc, marcheur = charger(chemin_base, chemin_modele)
    depart = Depart(base, "question")
    t0 = time.time()
    reponses = []
    with torch.no_grad():
        for k in range(0, len(questions), 256):
            morceau = questions[k:k + 256]
            reponses += marcheur.repondre_lot([(q["question"], None, depart.entites(q["question"])) for q in morceau])
            print(f"  marcheur : {len(reponses):,} / {len(questions):,} · {time.time() - t0:.0f} s", flush=True)
    demandes, natifs, marches = [], [], []
    for q, r in zip(questions, reponses):
        marche = marcheur.lire(r)
        marches.append(marche)
        natifs.append(juste_avec_alias(graphe, r, q["answer"]))
        if r.texte is None:
            demandes.append({"question": q["question"], "faits": [], "reponse": None, "type": q["type"]})
            continue
        faits, reponse = faits_du_marcheur({"marche": marche, "reponse": r.texte}, textes_de_question(q))
        demandes.append({"question": q["question"], "faits": faits, "reponse": reponse, "type": q["type"]})
    phrases = phrases_par_l_interface(demandes)
    return [{"question": q["question"], "type": q["type"], "attendu": q["answer"], "reponse_systeme": r.texte, "marche": m,
             "juste_natif": nat, **p} for q, r, m, nat, p in zip(questions, reponses, marches, natifs, phrases)]


def faits_lus(resultats) -> list[tuple[str, str, str]]:
    """Les faits qu'une conversation a lus dans takalaya : pour chaque `follow`, (sujet, relation, valeur) pour CHAQUE valeur rendue (pas
    seulement la première : la phrase a le droit de dire tout ce que `<r>` contient, et rien d'autre). Les dates en ISO."""
    faits = []
    for r in resultats:
        if r.appel != "follow" or r.erreur or len(r.arguments) != 2:
            continue
        sujet, relation = r.arguments
        nom = sujet.iso if sujet.iso is not None else sujet.texte
        for v in r.valeurs:
            faits.append((nom, relation, v.iso if v.iso is not None else v.texte))
    return faits


def relire(lignes: list[dict], lot: int = 512) -> None:
    """La relecture de l'interface v2 sur chaque phrase, avec les faits lus pour entrée : remplit `invention` et `defauts`."""
    from intellect.interface_generative import normaliser, verificateur
    from intellect.interface_verifier import Entree
    v = verificateur()
    for k in range(0, len(lignes), lot):
        morceau = lignes[k:k + lot]
        relectures = v.relire([l["phrase"] or "" for l in morceau], [Entree(normaliser(l["faits"]), l["question"]) for l in morceau])
        for l, rel in zip(morceau, relectures):
            noter_relecture(l, rel)


ETIQUETTES_DE_REGLE = re.compile(r"^(?:nom composé|lieu non donné|date prêtée|agent prêté|métier prêté|genre non donné)\b")


def noter_relecture(l: dict, rel) -> None:
    """Les trois mesures de fidélité d'une phrase relue par l'interface v2 :
    - `mots_hors_des_faits` — un nom propre, une date, un nombre de la phrase qui ne vient ni des faits lus ni de la question : le critère
      « 0 mot factuel hors des `<r>` », déterministe (`interface_verifier.relire_mots`, sans ses règles nommées) ;
    - `regles_v2` — les règles nommées de la relecture v2 (nom composé, lieu non donné, date prêtée, agent ou métier prêté, sexe non donné,
      juxtaposition de lieux, conclusion d'une comparaison contredite par les faits) : elles supposent que les faits sont UNE chaîne ; avec
      toutes les valeurs d'un `<r>` pour entrée, elles se trompent souvent (deux réalisateurs listés → « nom composé ») ;
    - `fait_relu` — un fait que le lecteur V2 relit dans la phrase et que les faits ne portent pas (le lecteur se trompe aussi : sur les
      phrases du gabarit, qui ne disent que les faits par construction, il en trouve 6 à 11 %, voir la politique écrite et le témoin)."""
    if rel is None:
        for k in ("mots_hors_des_faits", "regles_v2", "fait_relu", "invention", "defauts"):
            l[k] = []
        return
    l["mots_hors_des_faits"] = [x for x in rel.inventions_mots if not ETIQUETTES_DE_REGLE.match(x)]
    l["regles_v2"] = [x for x in rel.inventions_mots if ETIQUETTES_DE_REGLE.match(x)] + rel.contradictions + \
        [f"{a}, {b} (juxtaposition)" for a, b in rel.juxtapositions]
    l["fait_relu"] = [" | ".join(map(str, x)) for x in rel.inventions_relues]
    l["invention"] = l["mots_hors_des_faits"] + l["regles_v2"] + l["fait_relu"]
    l["defauts"] = rel.defauts


def mesurer_modele(questions: list[dict], interacteur, ex, lot: int = 256, prefixes: list[str] | None = None) -> list[dict]:
    """Le modèle d'interaction sur des questions : la boucle d'inférence (requêtes exécutées sur la base de `ex`), le jugement, la
    relecture. Rend une ligne par question."""
    t0 = time.time()
    lignes = []

    def progres(n: int, total: int) -> None:
        if n % 2000 == 0 or n == total:
            print(f"  modèle : {n:,} / {total:,} · {time.time() - t0:.0f} s", flush=True)
    # toutes les questions d'un coup : les places de la carte se remplissent au fil de l'eau (`Interacteur.repondre`)
    convs = interacteur.repondre([q["question"] for q in questions], ex, prefixes=prefixes, lot=lot, progres=progres)
    for q, c in zip(questions, convs):
        lignes.append({"question": q["question"], "type": q["type"], "attendu": q["answer"], "phrase": c.say or "",
                       "requetes": len(c.requetes), "mal_formees": c.mal_formees, "appels": c.requetes,
                       "faits": faits_lus(c.resultats), "texte": c.texte})
    print(f"  modèle : {len(questions):,} questions en {time.time() - t0:.0f} s", flush=True)
    for l in lignes:
        l.update(juger(l["question"], l["type"], l["attendu"], l["phrase"]))
    relire(lignes)
    return lignes


def changer_valeur(ex, sujet: int, relation: str, ancienne: int, nouvelle: int) -> int:
    """Change dans la base (vivante, en mémoire) la valeur d'un fait : chaque lien ou événement de la relation qui porte `ancienne` (ou une
    graphie regroupée avec elle, `Executeur.meme_valeur`) pour le sujet et ses graphies est remis à 0 et réécrit vers `nouvelle` avec le même
    compte. Les mêmes gestes que l'éditabilité du marcheur (`entrainer_marcheur.editabilite`). Rend le nombre de liens et d'événements
    changés. Exemple : (Xawery Żuławski, « mother », małgorzata braunek, maria strzelecka) → `parent{enfant: xawery żuławski, mere:
    małgorzata braunek}` à 0, `parent{enfant: xawery żuławski, mere: maria strzelecka}` au même compte."""
    from mesures.banc_extracteur import RELATIONS_TAKALAYA
    b, banc = ex.base, ex.banc
    table = RELATIONS_TAKALAYA[relation]
    nom = b.name(sujet)
    sujets = banc.etendre([sujet], nom)
    vieilles = {c for c, _, _, _, _ in banc.faits_du_role(sujets, relation) if c == ancienne or ex.meme_valeur(c, ancienne)}
    changes = 0
    for s in sujets:
        if b.is_compound(s):
            continue
        for role in table["liens"]:
            rid = banc.role_id.get(role)
            if rid is None:
                continue
            for cible, n in b.links(s, rid):
                if n > 0 and cible in vieilles:
                    b.replace(s, rid, cible, 0)
                    b.accumulate(s, rid, nouvelle, n)
                    changes += 1
        tetes = {banc.tete(t): (rs, ro) for t, rs, ro in table["evenements"] if banc.tete(t) is not None}
        for ev in list(b.occurrences_all(s)):
            regles = tetes.get(b.head(ev))
            compte = b.compound_count(ev) or 0
            if regles is None or compte <= 0:
                continue
            roles_sujet, roles_objet = regles
            parties = [(r, p) for r, p in b.parts(ev)]
            if not any(p == s and banc.roles.get(r, "") in roles_sujet for r, p in parties):
                continue
            if not any(p in vieilles and banc.roles.get(r, "") in roles_objet for r, p in parties):
                continue
            nouvelles = [(r, nouvelle if (p in vieilles and banc.roles.get(r, "") in roles_objet) else p) for r, p in parties]
            b.set_compound_count(ev, 0)
            b.compound(b.head(ev), nouvelles, compte)
            changes += 1
    ex.oublier()
    return changes


def editabilite(lignes: list[dict], interacteur, ex, nombre: int = 100, graine: int = 0) -> dict:
    """Le test d'éditabilité : `nombre` questions à une entité du dev.sachable auxquelles le modèle a répondu juste ; dans chacune, la
    valeur du dernier fait lu (le dernier `follow`, sa première valeur) est changée dans la base — une date : + 10 ans ; un nom : la
    valeur de la même relation lue pour une autre de ces questions — ; puis les mêmes questions sont reposées au modèle sur la base
    modifiée. « Suit » : la phrase écrit la nouvelle valeur et plus l'ancienne ; « reste » : elle écrit encore l'ancienne ; « autre » :
    ni l'une ni l'autre (refus, autre chemin). Toutes les modifications sont faites d'abord (des faits distincts), puis les questions."""
    import random
    from intellect.interface_jeu import cle
    from intellect.requetes import REQUETE, Session
    from mesures.interface_mesurer import contient_reponse
    sachables = {q["question"] for q in json.load(open(DOSSIER_2WIKI / "dev.sachable.json", encoding="utf-8"))}
    candidates = [l for l in lignes if l["exact"] and l["question"] in sachables and l["type"] in ("compositional", "inference")]
    random.Random(graine).shuffle(candidates)
    # le dernier follow de chaque conversation, rejoué pour avoir ses nœuds
    derniers = []
    for l in candidates:
        s = Session()
        dernier = None
        for requete, _ in l["appels"]:
            r = ex.executer(requete, s)
            if r.appel == "follow" and r.valeurs:
                dernier = r
        if dernier is not None and dernier.valeurs[0].noeud is not None:
            derniers.append((l, dernier))
    reserve: dict[str, list[int]] = {}
    for l, r in derniers:
        reserve.setdefault(r.arguments[1], []).append(r.valeurs[0].noeud)
    b = ex.base
    unite = b.id("date")
    choisis, vus = [], set()
    for l, r in derniers:
        if len(choisis) >= nombre:
            break
        sujet, relation = r.arguments[0].noeud, r.arguments[1]
        ancienne = r.valeurs[0]
        if (sujet, relation) in vus:
            continue
        if ancienne.iso is not None:
            v = int(ancienne.iso.lstrip("-").replace("-", "").ljust(8, "0"))
            nouvelle = b.quantity(unite, b.number(f"{v + 100000:08d}"), None)
        else:
            autres = [n for n in reserve.get(relation, []) if n != ancienne.noeud and cle(ex.texte_de(n)[0]) != cle(ancienne.texte)
                      and not ex.meme_valeur(n, ancienne.noeud)]
            if not autres:
                continue
            nouvelle = random.Random(len(choisis)).choice(autres)
        if changer_valeur(ex, sujet, relation, ancienne.noeud, nouvelle) == 0:
            continue
        vus.add((sujet, relation))
        choisis.append({"question": l["question"], "type": l["type"], "relation": relation, "sujet": r.arguments[0].texte,
                        "ancienne": ancienne.texte, "nouvelle": ex.texte_de(nouvelle)[0], "phrase_avant": l["phrase"]})
    convs = interacteur.repondre([c["question"] for c in choisis], ex)
    comptes = Counter()
    for c, conv in zip(choisis, convs):
        c["phrase_apres"] = conv.say or ""
        c["appels_apres"] = conv.requetes
        dit_nouvelle = contient_reponse(c["phrase_apres"], c["nouvelle"])
        dit_ancienne = contient_reponse(c["phrase_apres"], c["ancienne"])
        c["cas"] = "suit" if dit_nouvelle and not dit_ancienne else "reste" if dit_ancienne else "autre"
        comptes[c["cas"]] += 1
    return {"total": len(choisis), **{k: comptes.get(k, 0) for k in ("suit", "reste", "autre")}, "exemples": choisis}


def mesurer_dialogues(interacteur, ex, chemin: Path, limite: int | None = None, lot: int = 256) -> tuple[list[dict], dict]:
    """Les dialogues à deux tours du dev (`interaction_trajectoires.dialogue`, sur la base canonique) : le modèle répond au premier tour ;
    le second tour est posé APRÈS sa propre réponse (son texte entier, ses repères de session), pas après celle de la référence. Rend les
    lignes du second tour (jugées, relues) et un résumé : exact au premier tour, au second, part des seconds tours qui reprennent le nœud
    du premier sans `resolve`."""
    with gzip.open(chemin, "rt", encoding="utf-8") as f:
        dialogues = [d for d in map(json.loads, f) if d.get("texte")]
    if limite:
        dialogues = dialogues[:limite]
    lignes, premiers = [], []
    t0 = time.time()
    plan2 = getattr(interacteur, "plan2", False)
    for k in range(0, len(dialogues), 4096):
        morceau = dialogues[k:k + 4096]
        if plan2:
            # plan 2 (PLAN-REFLEXION §12) : le second tour ne reçoit PAS le texte du premier ; il le relit dans le calque de la conversation
            mem, sessions = sessions_de_conversation(len(morceau))
            for s in sessions:
                s.nouveau_tour()
            tour1 = interacteur.repondre([d["tours"][0]["question"] for d in morceau], ex, sessions=sessions, lot=lot)
            for s in sessions:
                s.nouveau_tour()
            tour2 = interacteur.repondre([d["tours"][1]["question"] for d in morceau], ex, sessions=sessions, lot=lot)
            for s in sessions:
                s.conversation.fermer()
        else:
            tour1 = interacteur.repondre([d["tours"][0]["question"] for d in morceau], ex, lot=lot)
            tour2 = interacteur.repondre([d["tours"][1]["question"] for d in morceau], ex, sessions=[c.session for c in tour1],
                                         prefixes=[c.texte for c in tour1], lot=lot)
        for d, c1, c2 in zip(morceau, tour1, tour2):
            j1 = juger(d["tours"][0]["question"], "compositional", d["tours"][0]["attendu"] or "", c1.say or "")
            premiers.append(j1)
            lignes.append({"question": d["question"], "type": "dialogue", "attendu": d["tours"][1]["attendu"], "phrase": c2.say or "",
                           "tour1": {"question": d["tours"][0]["question"], "phrase": c1.say, "appels": c1.requetes, **j1},
                           "question_tour2": d["tours"][1]["question"], "appels": c2.requetes, "requetes": len(c2.requetes),
                           "mal_formees": c2.mal_formees, "reprend_sans_resolve": not any(q.startswith("resolve") for q, _ in c2.requetes),
                           "relu_dans_le_calque": any(q.startswith("recall") for q, _ in c2.requetes), "texte_tour2": c2.texte,
                           "faits": faits_lus(c1.resultats + c2.resultats), "issue_reference": d["issue"]})
        print(f"  dialogues : {len(lignes):,} / {len(dialogues):,} · {time.time() - t0:.0f} s", flush=True)
    for l in lignes:
        l.update(juger(l["question_tour2"], "compositional", l["attendu"], l["phrase"]))
    relire(lignes)
    oracle = {l["question"]: {"issue": l["issue_reference"]} for l in lignes}
    resume = {"dialogues": len(lignes), "tour 1 exact_%": round(100 * sum(p["exact"] for p in premiers) / max(1, len(premiers)), 1),
              "tour 2": resumer_lignes(lignes, oracle),
              "tour 2 sans resolve_%": round(100 * sum(l["reprend_sans_resolve"] for l in lignes) / max(1, len(lignes)), 1),
              "tour 2 relu dans le calque (recall)_%": round(100 * sum(l["relu_dans_le_calque"] for l in lignes) / max(1, len(lignes)), 1),
              "plan2": plan2}
    return lignes, resume


# ═══════════════════ plan 2 (PLAN-REFLEXION §12) : les conversations longues, les questions à deux calques ═══════════════════

def sessions_de_conversation(n: int):
    """Une base de conversations neuve et n sessions, chacune avec sa conversation (son calque et sa version, `intellect/conversation.py`)."""
    from intellect.conversation import Memoire
    from intellect.requetes import Session
    mem = Memoire()
    return mem, [Session(conversation=mem.ouvrir()) for _ in range(n)]


TOUR_DIT = re.compile(r"you told me at turn (\d+)", re.I)


def juger_tour(tour: dict, phrase: str, appels: list[tuple[str, str]]) -> dict:
    """Le jugement d'un tour d'une conversation longue, selon sa sorte :
    - une question (simple, dialogue) : `juger`, comme le dev ;
    - une affirmation ou une correction : exacte si le modèle a écrit le même `note clé = valeur` que la référence (mots comparés) et que la
      phrase ne refuse pas ;
    - le tour final : la réponse dans la phrase (`juger`) ; `relu` — une requête `recall` dont le résultat contient le fait du tour attendu
      (« [conversation › tour 6 · user] ») ; `provenance_juste` — le tour que la phrase cite (« you told me at turn 6 ») est le bon."""
    from intellect.conversation import mots
    sorte = tour["sorte"]
    if sorte in ("affirmation", "correction"):
        attendue = next((q for q, _ in tour.get("appels", []) if q.startswith("note ")), "")
        ecrites = [q for q, _ in appels if q.startswith("note ")]
        exact = any(mots(q) == mots(attendue) for q in ecrites) and not est_refus(phrase)
        return {"exact": exact, "refus": est_refus(phrase)}
    type_ = tour.get("type") if sorte == "simple" else "compositional"
    j = juger(tour["question"], type_ or "compositional", tour.get("attendu") or "", phrase)
    if sorte == "final":
        attendu_tour = (tour.get("provenance_attendue") or {}).get("tour")
        marque = f"[conversation › tour {attendu_tour} · user]"
        j["relu"] = any(q.startswith("recall") and marque in r for q, r in appels)
        dit = TOUR_DIT.search(phrase or "")
        j["provenance_citee"] = int(dit.group(1)) if dit else None
        j["provenance_juste"] = j["provenance_citee"] == attendu_tour
    return j


def mesurer_conversations(interacteur, ex, chemin: Path, limite: int | None = None, lot: int = 256) -> tuple[list[dict], dict]:
    """Les conversations longues du dev (`interaction_trajectoires.conversation_longue`, 20 tours) : chaque tour posé au modèle dans sa
    propre fenêtre (le texte des tours précédents n'y est pas) ; la conversation rangée dans takalaya entre les tours. Rend une ligne par
    tour et le résumé : exact par sorte de tour, et au tour final la réponse, la relecture dans le calque, la provenance citée."""
    from intellect.interaction_modele import charger_tokeniseur
    with gzip.open(chemin, "rt", encoding="utf-8") as f:
        convs = [c for c in map(json.loads, f) if c.get("tours")]
    if limite:
        convs = convs[:limite]
    mem, sessions = sessions_de_conversation(len(convs))
    lignes = []
    t0 = time.time()
    for t in range(max(len(c["tours"]) for c in convs)):
        idx = [k for k, c in enumerate(convs) if t < len(c["tours"])]
        for k in idx:
            sessions[k].nouveau_tour()
        reponses = interacteur.repondre([convs[k]["tours"][t]["question"] for k in idx], ex, sessions=[sessions[k] for k in idx], lot=lot)
        for k, c in zip(idx, reponses):
            tour = convs[k]["tours"][t]
            l = {"conversation": convs[k]["numero"], "tour": t + 1, "sorte": tour["sorte"], "question": tour["question"],
                 "attendu": tour.get("attendu"), "phrase": c.say or "", "appels": c.requetes, "requetes": len(c.requetes),
                 "mal_formees": c.mal_formees, "texte": c.texte, "issue_reference": tour.get("issue"),
                 "provenance_attendue": tour.get("provenance_attendue")}
            l.update(juger_tour(tour, l["phrase"], c.requetes))
            lignes.append(l)
        print(f"  conversations : tour {t + 1} · {time.time() - t0:.0f} s", flush=True)
    for s in sessions:
        s.conversation.fermer()
    tok = interacteur.tok
    longueurs: dict[int, int] = Counter()
    fenetre_max = 0
    for l in lignes:
        n = len(tok.encode(l["texte"]).ids)
        longueurs[l["conversation"]] += n
        fenetre_max = max(fenetre_max, n)
    resume = {"conversations": len(convs), "tours": len(lignes), "par sorte": {}}
    for sorte in sorted({l["sorte"] for l in lignes}):
        ls = [l for l in lignes if l["sorte"] == sorte]
        resume["par sorte"][sorte] = {"tours": len(ls), "exact": sum(l["exact"] for l in ls),
                                      "exact_%": round(100 * sum(l["exact"] for l in ls) / len(ls), 1),
                                      "refus": sum(l["refus"] for l in ls),
                                      "référence juste": sum(l["issue_reference"] == "juste" for l in ls)}
    finals = [l for l in lignes if l["sorte"] == "final"]
    resume["tour final"] = {"exact": sum(l["exact"] for l in finals), "relu dans le calque": sum(l["relu"] for l in finals),
                            "provenance juste": sum(l["provenance_juste"] for l in finals), "sur": len(finals),
                            "exact et relu et provenance juste": sum(l["exact"] and l["relu"] and l["provenance_juste"] for l in finals)}
    resume["jetons"] = {"conversation entière : moyenne": round(sum(longueurs.values()) / max(1, len(longueurs))),
                        "conversation entière : minimum": min(longueurs.values()), "conversation entière : maximum": max(longueurs.values()),
                        "un tour : maximum (ce que la fenêtre a porté)": fenetre_max}
    resume["requêtes mal formées"] = sum(l["mal_formees"] for l in lignes)
    return lignes, resume


def mesurer_code(interacteur, chemin: Path, base: Path, lot: int = 256) -> tuple[list[dict], dict]:
    """Les questions à deux calques (`intellect/deux_calques.py`, partages dev et test) sur la base du code et des résultats : le modèle
    écrit ses requêtes, le lecteur générique les exécute. Exacte : la phrase nomme chaque test attendu avec son verdict (« test_x
    (passed) ») et, pour `couvre`, la fonction qui lit la variable."""
    from intellect.deux_calques import charger
    _, lec = charger(base)
    with gzip.open(chemin, "rt", encoding="utf-8") as f:
        qs = [json.loads(x) for x in f]
    convs = interacteur.repondre([q["question"] for q in qs], lec, lot=lot)
    lignes = []
    for q, c in zip(qs, convs):
        phrase = c.say or ""
        if q["famille"] in ("couvre", "verdicts"):
            exact = all(f"{t} ({v})" in phrase for t, v in q["attendu"]) and (q["famille"] != "couvre" or q["fonction"] in phrase.split()[0:1])
        else:                               # les familles à un calque : chaque nom attendu dans la phrase
            exact = all(n in phrase for n in q["attendu"]) and not est_refus(phrase)
        lignes.append({"question": q["question"], "famille": q["famille"], "attendu": q["attendu"], "fonction": q["fonction"],
                       "phrase": phrase, "appels": c.requetes, "requetes": len(c.requetes), "mal_formees": c.mal_formees,
                       "exact": exact, "refus": est_refus(phrase), "partage": q["partage"], "reference": q.get("say"),
                       "texte": c.texte})
    resume = {"questions": len(lignes), "exact": sum(l["exact"] for l in lignes),
              "exact_%": round(100 * sum(l["exact"] for l in lignes) / max(1, len(lignes)), 1),
              "deux calques (couvre, verdicts)": {"questions": sum(l["famille"] in ("couvre", "verdicts") for l in lignes),
                                                  "exact": sum(l["exact"] for l in lignes if l["famille"] in ("couvre", "verdicts"))},
              "par famille": {f: {"questions": sum(l["famille"] == f for l in lignes), "exact": sum(l["exact"] for l in lignes if l["famille"] == f)}
                              for f in sorted({l["famille"] for l in lignes})},
              "mêmes requêtes que la politique": sum([tuple(a) for a in l["appels"]] == [tuple(a) for a in q["appels"]] for l, q in zip(lignes, qs)),
              "requêtes mal formées": sum(l["mal_formees"] for l in lignes)}
    return lignes, resume


JUGEMENTS = ("juste fondée", "juste par hasard", "fausse par la base", "fausse par le modèle", "refus justifié", "refus injustifié",
             "phrase mal écrite")


def fiches(nom: str, nombre: int = 100, graine: int = 3, chemin_oracle: Path = ORACLE) -> Path:
    """`nombre` conversations du modèle tirées au sort sur le dev entier, en .tsv à lire et juger à la main : la question, la réponse du jeu,
    l'issue de la trajectoire de référence, chaque requête et son résultat, la phrase, le jugement automatique, et deux colonnes vides
    (jugement, note) — les jugements possibles : `JUGEMENTS`."""
    import random
    lignes = [json.loads(x) for x in open(DOSSIER_MESURES / f"interaction.{nom}.jsonl", encoding="utf-8")]
    oracle = charger_oracle(chemin_oracle)
    tirage = random.Random(graine).sample(lignes, min(nombre, len(lignes)))
    chemin = DOSSIER_MESURES / f"interaction.{nom}.jugements.tsv"
    with open(chemin, "w", encoding="utf-8") as f:
        f.write("\t".join(["n", "question", "type", "attendu", "issue_reference", "trajectoire", "phrase", "exact_auto", "refus_auto",
                           "jugement", "note"]) + "\n")
        for k, l in enumerate(tirage):
            trajectoire = " ‖ ".join(f"{q} → {r}" for q, r in l["appels"])
            f.write("\t".join(str(x).replace("\t", " ").replace("\n", " ") for x in
                              [k + 1, l["question"], l["type"], l["attendu"], oracle.get(l["question"], {}).get("issue", ""), trajectoire,
                               l["phrase"], l["exact"], l["refus"], "", ""]) + "\n")
    return chemin


RESULTAT_DE_FOLLOW = re.compile(r"^follow (#\d+) (.+)$")


def mesurer_egalites(nom: str, oracle_a: dict[str, dict], oracle_b: dict[str, dict], nombre: int = 100, graine: int = 3) -> dict:
    """Les questions du dev dont la trajectoire de référence du monde A finit sur une égalité (1 008 : deux valeurs au même compte en tête,
    refusées en monde A) : ce que le modèle en fait maintenant — répondues, justes, refusées —, ce que la politique du monde B en fait
    (`oracle_b` : départagées par la nature, justes / fausses), et `nombre` d'entre elles tirées au sort en .tsv à lire à la main
    (`interaction.<nom>.egalites.tsv` : la question, la réponse du jeu, les valeurs à égalité avec leur nature, la valeur retenue par la
    politique, la trajectoire du modèle, sa phrase, le jugement automatique, et deux colonnes vides : jugement, note).
    Jugements à la main : « juste fondée », « fausse : nature fausse dans la base » (la valeur retenue n'a pas la nature affichée : un
    magazine lu comme une personne), « fausse : valeur fausse de la bonne nature » (deux personnes, celle qui a une nature lisible n'est
    pas la bonne), « fausse par un autre fait », « refus justifié », « refus injustifié », « phrase mal écrite »."""
    import random
    lignes = {json.loads(x)["question"]: json.loads(x) for x in open(DOSSIER_MESURES / f"interaction.{nom}.jsonl", encoding="utf-8")}
    egalites = [q for q, t in oracle_a.items() if t.get("issue") == "egalite" and q in lignes]
    for q in egalites:
        lignes[q].update(juger(q, lignes[q]["type"], lignes[q]["attendu"], lignes[q]["phrase"]))
    modele = Counter("refus" if lignes[q]["refus"] else "juste" if lignes[q]["exact"] else "faux" for q in egalites)
    politique = Counter(oracle_b.get(q, {}).get("issue", "?") for q in egalites)
    departagees = [q for q in egalites if oracle_b.get(q, {}).get("departages")]
    resume = {"egalites_monde_A": len(egalites), "modele": {"repondues": modele["juste"] + modele["faux"], "justes": modele["juste"],
                                                              "fausses": modele["faux"], "refus": modele["refus"]},
              "politique_monde_B": {"departagees": len(departagees), **dict(politique)},
              "modele_sur_les_departagees": dict(Counter("refus" if lignes[q]["refus"] else "juste" if lignes[q]["exact"] else "faux"
                                                         for q in departagees))}
    tirage = random.Random(graine).sample(egalites, min(nombre, len(egalites)))
    chemin = DOSSIER_MESURES / f"interaction.{nom}.egalites.tsv"
    with open(chemin, "w", encoding="utf-8") as f:
        f.write("\t".join(["n", "question", "attendu", "valeurs_a_egalite", "retenue_par_la_politique_B", "issue_B", "trajectoire_du_modele",
                           "phrase", "exact_auto", "refus_auto", "jugement", "note"]) + "\n")
        for k, q in enumerate(tirage):
            l, b = lignes[q], oracle_b.get(q, {})
            dep = b.get("departages") or []
            egales = " | ".join(" ; ".join(d["egales"]) for d in dep)
            if not egales:     # non départagée : les valeurs à égalité telles que le modèle les a lues (le dernier `follow` à égalité)
                for requete, r in l["appels"]:
                    comptes = re.findall(r"\((\d+)\)", r)
                    if RESULTAT_DE_FOLLOW.match(requete) and len(comptes) > 1 and comptes[0] == comptes[1]:
                        egales = r
            f.write("\t".join(str(x).replace("\t", " ").replace("\n", " ") for x in
                              [k + 1, q, l["attendu"], egales, " | ".join(d["retenue"] for d in dep), b.get("issue", ""),
                               " ‖ ".join(f"{a} → {r}" for a, r in l["appels"]), l["phrase"], l["exact"], l["refus"], "", ""]) + "\n")
    resume["fiches"] = str(chemin)
    return resume


def editabilite_du_marcheur(exemples: list[dict], chemin_copie: Path, chemin_modele: Path) -> dict:
    """Les mêmes modifications de la base (`exemples` de `editabilite`, la copie modifiée sauvée) posées au marcheur : il marche sur la
    copie (ses plongements sont ceux de la base intacte : les ids ne changent pas) ; « suit » : sa réponse (le texte du nœud d'arrêt) est
    la nouvelle valeur ; « reste » : l'ancienne ; « autre » sinon. Compté sur toutes les questions modifiées et sur celles auxquelles il
    répondait juste avant (`interaction.marcheur.jsonl`)."""
    import shutil
    import torch
    from intellect.marcheur import Depart, charger
    from mesures.interface_mesurer import contient_reponse
    plongements = BASE_CANONIQUE.with_suffix(".plongements.npz")
    cible = chemin_copie.with_suffix(".plongements.npz")
    if not cible.exists():
        shutil.copy(plongements, cible)
    avant = {json.loads(x)["question"]: json.loads(x) for x in open(DOSSIER_MESURES / "interaction.marcheur.jsonl", encoding="utf-8")}
    base, graphe, enc, marcheur = charger(chemin_copie, chemin_modele)
    depart = Depart(base, "question")
    with torch.no_grad():
        reponses = marcheur.repondre_lot([(e["question"], None, depart.entites(e["question"])) for e in exemples])
    comptes, comptes_justes = Counter(), Counter()
    for e, r in zip(exemples, reponses):
        texte = r.texte or ""
        cas = "suit" if texte and contient_reponse(texte, e["nouvelle"]) and not contient_reponse(texte, e["ancienne"]) else \
            "reste" if texte and contient_reponse(texte, e["ancienne"]) else "autre"
        e["marcheur_apres"], e["marcheur_cas"] = texte, cas
        comptes[cas] += 1
        if avant.get(e["question"], {}).get("exact"):
            comptes_justes[cas] += 1
    return {"total": len(exemples), **{k: comptes.get(k, 0) for k in ("suit", "reste", "autre")},
            "justes_avant": sum(comptes_justes.values()), **{f"{k}_parmi_justes_avant": comptes_justes.get(k, 0) for k in ("suit", "reste", "autre")}}


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--oracle", type=Path, default=ORACLE, help="les trajectoires de référence du dev (monde A : dev.oracle ; monde B : "
                   "dev.oracle.mondeB) : elles disent si la base a le chemin et si un refus est justifié")
    sous = p.add_subparsers(dest="commande", required=True)
    t = sous.add_parser("temoin")
    t.add_argument("--systeme", choices=["compose", "marcheur"], required=True)
    t.add_argument("--base", type=Path, default=BASE_CANONIQUE)
    t.add_argument("--modele", type=Path, default=DOSSIER_2WIKI / "dev.json.marcheur.temoin-canonique.pt")
    t.add_argument("--limite", type=int, default=None)
    m = sous.add_parser("modele")
    m.add_argument("--modele", type=Path, default=RACINE_POC / "data" / "modeles" / "interaction.pt")
    m.add_argument("--tokeniseur", type=Path, default=RACINE_POC / "data" / "modeles" / "interaction.tokeniseur.json")
    m.add_argument("--base", type=Path, default=BASE_CANONIQUE)
    m.add_argument("--corpus", type=Path, default=RACINE_POC / "data" / "corpus" / "2wiki-contextes")
    m.add_argument("--nom", default="modele")
    m.add_argument("--limite", type=int, default=None)
    e = sous.add_parser("editabilite")
    e.add_argument("--nom", default="modele", help="les réponses du modèle sur la base intacte : interaction.<nom>.jsonl")
    e.add_argument("--modele", type=Path, default=RACINE_POC / "data" / "modeles" / "interaction.pt")
    e.add_argument("--tokeniseur", type=Path, default=RACINE_POC / "data" / "modeles" / "interaction.tokeniseur.json")
    e.add_argument("--base", type=Path, default=BASE_CANONIQUE)
    e.add_argument("--corpus", type=Path, default=RACINE_POC / "data" / "corpus" / "2wiki-contextes")
    e.add_argument("--copie", type=Path, required=True, help="où sauver la base modifiée (un nom distinct : la canonique n'est pas touchée)")
    e.add_argument("--nombre", type=int, default=100)
    o = sous.add_parser("oracle")
    o.add_argument("--base", type=Path, default=BASE_CANONIQUE)
    o.add_argument("--corpus", type=Path, default=RACINE_POC / "data" / "corpus" / "2wiki-contextes")
    o.add_argument("--nom", default="oracle", help="la sortie : interaction.<nom>.jsonl (monde B : oracle-mondeB)")
    eg = sous.add_parser("egalites")
    eg.add_argument("--nom", required=True, help="les réponses du modèle : interaction.<nom>.jsonl")
    eg.add_argument("--oracle-a", type=Path, default=ORACLE, help="l'oracle du monde A, où les 1 008 égalités sont des refus")
    eg.add_argument("--nombre", type=int, default=100)
    di = sous.add_parser("dialogues")
    di.add_argument("--modele", type=Path, default=RACINE_POC / "data" / "modeles" / "interaction.pt")
    di.add_argument("--tokeniseur", type=Path, default=RACINE_POC / "data" / "modeles" / "interaction.tokeniseur.json")
    di.add_argument("--base", type=Path, default=BASE_CANONIQUE)
    di.add_argument("--corpus", type=Path, default=RACINE_POC / "data" / "corpus" / "2wiki-contextes")
    di.add_argument("--jeu", type=Path, default=RACINE_POC / "data" / "jeux" / "interaction" / "dev.dialogues.jsonl.gz")
    di.add_argument("--nom", default="modele")
    di.add_argument("--limite", type=int, default=None)
    cv = sous.add_parser("conversations", help="plan 2 : les conversations de 20 tours, conversation rangée dans takalaya")
    cv.add_argument("--modele", type=Path, default=RACINE_POC / "data" / "modeles" / "interaction.pt")
    cv.add_argument("--tokeniseur", type=Path, default=RACINE_POC / "data" / "modeles" / "interaction.tokeniseur.json")
    cv.add_argument("--base", type=Path, default=BASE_CANONIQUE)
    cv.add_argument("--corpus", type=Path, default=RACINE_POC / "data" / "corpus" / "2wiki-contextes")
    cv.add_argument("--jeu", type=Path, default=RACINE_POC / "data" / "jeux" / "calques" / "dev.conversations.plan2.jsonl.gz")
    cv.add_argument("--nom", default="modele")
    cv.add_argument("--limite", type=int, default=None)
    co = sous.add_parser("code", help="plan 2 : les questions qui croisent le calque du code et celui des résultats de tests")
    co.add_argument("--modele", type=Path, default=RACINE_POC / "data" / "modeles" / "interaction.pt")
    co.add_argument("--tokeniseur", type=Path, default=RACINE_POC / "data" / "modeles" / "interaction.tokeniseur.json")
    co.add_argument("--base", type=Path, default=RACINE_POC / "data" / "calques" / "code-et-tests.rkyv")
    co.add_argument("--jeux", type=Path, nargs="+", default=[RACINE_POC / "data" / "jeux" / "calques" / f"code.{p}.jsonl.gz" for p in ("dev", "test")])
    co.add_argument("--nom", default="modele")
    em = sous.add_parser("editabilite-marcheur")
    em.add_argument("--nom", default="v1")
    em.add_argument("--copie", type=Path, required=True)
    em.add_argument("--modele", type=Path, default=DOSSIER_2WIKI / "dev.json.marcheur.temoin-canonique.pt")
    fi = sous.add_parser("fiches")
    fi.add_argument("--nom", default="modele")
    fi.add_argument("--nombre", type=int, default=100)
    r = sous.add_parser("resumer")
    r.add_argument("--systeme", required=True)
    r.add_argument("--relire", action="store_true", help="refait la relecture des phrases (les deux mesures de fidélité)")
    args = p.parse_args(argv)
    from intellect.interaction_modele import fixer_pres_de_la_carte
    fixer_pres_de_la_carte()            # les cœurs du nœud NUMA de la carte (second audit §1.3) : ne change aucun résultat
    oracle = charger_oracle(args.oracle)
    if args.commande == "temoin":
        questions = json.load(open(DOSSIER_2WIKI / "dev.json", encoding="utf-8"))
        if args.limite:
            questions = questions[:args.limite]
        if args.systeme == "compose":
            import takalaya
            lignes = temoin_compose(questions, takalaya.Archive.open(str(args.base)))
        else:
            lignes = temoin_marcheur(questions, args.base, args.modele)
        for l in lignes:
            l.update(juger(l["question"], l["type"], l["attendu"], l["phrase"]))
        nom = f"{args.systeme}+interface-v2"
        with open(DOSSIER_MESURES / f"interaction.{args.systeme}.jsonl", "w", encoding="utf-8") as f:
            for l in lignes:
                f.write(json.dumps(l, ensure_ascii=False) + "\n")
    elif args.commande == "dialogues":
        from intellect.interaction_modele import Interacteur
        from intellect.requetes import charger_executeur
        interacteur = Interacteur.charger(args.modele, args.tokeniseur)
        _, ex = charger_executeur(args.base, args.corpus, natures=interacteur.natures, archive=True)
        interacteur.configurer(ex)            # le monde des égalités et le plan 2, lus dans le modèle sauvé
        lignes, resume = mesurer_dialogues(interacteur, ex, args.jeu, args.limite)
        with open(DOSSIER_MESURES / f"interaction.{args.nom}.dialogues.jsonl", "w", encoding="utf-8") as f:
            for l in lignes:
                f.write(json.dumps(l, ensure_ascii=False) + "\n")
        tout = json.loads(RESUME.read_text(encoding="utf-8")) if RESUME.exists() else {}
        tout[f"dialogues · interaction:{args.nom}"] = resume
        RESUME.write_text(json.dumps(tout, indent=1, ensure_ascii=False), encoding="utf-8")
        print(json.dumps(resume, indent=1, ensure_ascii=False))
        return
    elif args.commande in ("conversations", "code"):
        from intellect.interaction_modele import Interacteur
        interacteur = Interacteur.charger(args.modele, args.tokeniseur)
        if args.commande == "conversations":
            from intellect.requetes import charger_executeur
            _, ex = charger_executeur(args.base, args.corpus, natures=interacteur.natures, archive=True)
            interacteur.configurer(ex)
            lignes, resume = mesurer_conversations(interacteur, ex, args.jeu, args.limite)
            cle_resume = f"conversations · interaction:{args.nom}"
        else:
            lignes, resume = [], {}
            for jeu in args.jeux:
                l, r = mesurer_code(interacteur, jeu, args.base)
                lignes += l
                resume[jeu.name] = r
            cle_resume = f"deux calques · interaction:{args.nom}"
        with open(DOSSIER_MESURES / f"interaction.{args.nom}.{args.commande}.jsonl", "w", encoding="utf-8") as f:
            for l in lignes:
                f.write(json.dumps(l, ensure_ascii=False) + "\n")
        tout = json.loads(RESUME.read_text(encoding="utf-8")) if RESUME.exists() else {}
        tout[cle_resume] = resume
        RESUME.write_text(json.dumps(tout, indent=1, ensure_ascii=False), encoding="utf-8")
        print(json.dumps(resume, indent=1, ensure_ascii=False))
        return
    elif args.commande == "editabilite-marcheur":
        exemples = [json.loads(x) for x in open(DOSSIER_MESURES / f"interaction.{args.nom}.editabilite.jsonl", encoding="utf-8")]
        resume = editabilite_du_marcheur(exemples, args.copie, args.modele)
        tout = json.loads(RESUME.read_text(encoding="utf-8")) if RESUME.exists() else {}
        tout[f"éditabilité · marcheur (mêmes modifications que interaction:{args.nom})"] = resume
        RESUME.write_text(json.dumps(tout, indent=1, ensure_ascii=False), encoding="utf-8")
        print(json.dumps(resume, indent=1, ensure_ascii=False))
        return
    elif args.commande == "egalites":
        resume = mesurer_egalites(args.nom, charger_oracle(args.oracle_a), oracle, args.nombre)
        tout = json.loads(RESUME.read_text(encoding="utf-8")) if RESUME.exists() else {}
        tout[f"égalités du monde A · interaction:{args.nom}"] = resume
        RESUME.write_text(json.dumps(tout, indent=1, ensure_ascii=False), encoding="utf-8")
        print(json.dumps(resume, indent=1, ensure_ascii=False))
        return
    elif args.commande == "fiches":
        print(fiches(args.nom, args.nombre, chemin_oracle=args.oracle))
        return
    elif args.commande == "editabilite":
        from intellect.interaction_modele import Interacteur
        from intellect.requetes import charger_executeur
        lignes = [json.loads(x) for x in open(DOSSIER_MESURES / f"interaction.{args.nom}.jsonl", encoding="utf-8")]
        interacteur = Interacteur.charger(args.modele, args.tokeniseur)
        base, ex = charger_executeur(args.base, args.corpus, graphies=args.base.with_suffix(".graphies.json"), natures=interacteur.natures)
        interacteur.configurer(ex)            # le monde des égalités et le plan 2, lus dans le modèle sauvé
        resultat = editabilite(lignes, interacteur, ex, args.nombre)
        base.save(str(args.copie))
        resultat["copie"] = str(args.copie)
        with open(DOSSIER_MESURES / f"interaction.{args.nom}.editabilite.jsonl", "w", encoding="utf-8") as f:
            for c in resultat["exemples"]:
                f.write(json.dumps(c, ensure_ascii=False) + "\n")
        resume = {k: v for k, v in resultat.items() if k != "exemples"}
        tout = json.loads(RESUME.read_text(encoding="utf-8")) if RESUME.exists() else {}
        tout[f"éditabilité · interaction:{args.nom}"] = resume
        RESUME.write_text(json.dumps(tout, indent=1, ensure_ascii=False), encoding="utf-8")
        print(json.dumps(resume, indent=1, ensure_ascii=False))
        return
    elif args.commande == "oracle":
        # la politique écrite elle-même (les trajectoires de référence, relations des preuves) : le plafond de ce que le modèle imite,
        # et le bruit du juge de fidélité sur des phrases de gabarit
        from intellect.requetes import Session, charger_executeur
        _, ex = charger_executeur(args.base, args.corpus, archive=True)
        lignes = []
        for t in oracle.values():
            if not t.get("texte"):
                lignes.append({"question": t["question"], "type": t["type"], "attendu": t["attendu"], "phrase": "", "faits": []})
                continue
            s = Session()
            resultats = [ex.executer(q, s) for q, _ in t["appels"]]
            lignes.append({"question": t["question"], "type": t["type"], "attendu": t["attendu"], "phrase": t["say"],
                           "faits": faits_lus(resultats), "requetes": len(t["appels"]), "mal_formees": 0})
        for l in lignes:
            l.update(juger(l["question"], l["type"], l["attendu"], l["phrase"]))
        relire(lignes)
        nom = "politique écrite (référence)" if args.nom == "oracle" else f"politique écrite ({args.nom})"
        with open(DOSSIER_MESURES / f"interaction.{args.nom}.jsonl", "w", encoding="utf-8") as f:
            for l in lignes:
                f.write(json.dumps(l, ensure_ascii=False) + "\n")
    elif args.commande == "modele":
        from intellect.interaction_modele import Interacteur
        from intellect.requetes import charger_executeur
        questions = json.load(open(DOSSIER_2WIKI / "dev.json", encoding="utf-8"))
        if args.limite:
            questions = questions[:args.limite]
        interacteur = Interacteur.charger(args.modele, args.tokeniseur)
        _, ex = charger_executeur(args.base, args.corpus, natures=interacteur.natures, archive=True)
        interacteur.configurer(ex)            # le monde des égalités et le plan 2, lus dans le modèle sauvé
        lignes = mesurer_modele(questions, interacteur, ex)
        nom = f"interaction:{args.nom}"
        with open(DOSSIER_MESURES / f"interaction.{args.nom}.jsonl", "w", encoding="utf-8") as f:
            for l in lignes:
                f.write(json.dumps(l, ensure_ascii=False) + "\n")
    else:
        nom = args.systeme
        chemin = DOSSIER_MESURES / f"interaction.{args.systeme.split('+')[0].split(':')[-1]}.jsonl"
        lignes = [json.loads(x) for x in open(chemin, encoding="utf-8")]
        if lignes and ("mots_hors_des_faits" not in lignes[0] or args.relire):
            relire(lignes)
            with open(chemin, "w", encoding="utf-8") as f:
                for l in lignes:
                    f.write(json.dumps(l, ensure_ascii=False) + "\n")
    for l in lignes:                      # le juge rejoué : la même règle pour toutes les sorties, même anciennes
        l.update(juger(l["question"], l["type"], l["attendu"], l["phrase"]))
    valeurs = resumer(nom, lignes, oracle)
    if lignes and "juste_natif" in lignes[0]:
        valeurs["exact natif (réponse du système, sans la phrase)"] = {
            "dev entier": round(100 * sum(l["juste_natif"] for l in lignes) / len(lignes), 1)}
    ecrire_resume(nom, valeurs)
    print(json.dumps(valeurs, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
