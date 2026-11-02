"""Le banc du groupe G5b : comptes, exemples tenus à part et mesure sans réseau des trois chantiers.

    cd poc && ../.venv/bin/python -m tuteurs.g5b_texte_lecture_suite_banc sauts      # cas 3 par saut : comptes du train (~3 min) + mesure
    cd poc && ../.venv/bin/python -m tuteurs.g5b_texte_lecture_suite_banc alertes    # « faut-il vérifier ce fait ? » + politique
    cd poc && ../.venv/bin/python -m tuteurs.g5b_texte_lecture_suite_banc lieux      # cas 15 : homonymes de lieux, P131 de Wikidata

Le partage :
- cas 3 par saut : comptes sur les 167 454 questions du train de 2Wiki, mesure sur les 12 576 questions du dev (le partage de G5 ; aucune
  question du dev n'est au train, les gabarits sont communs) ;
- alertes : les quelques constantes (table des signaux → part d'erreurs, seuil) sont réglées sur les questions de rang pair du dev ; la
  mesure qui compte est celle des questions de rang impair (le partage de G5) ; la politique est rapportée aussi sur les 31 120 faits ;
- cas 15 : aucun compte appris ; les candidats et leurs englobants viennent de Wikidata, l'attendu de `evidences_id` de 2Wiki.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE_POC))

from tuteurs import Exemple, couverture, ecrire_mesure  # noqa: E402
from tuteurs import g5_texte_lecture as g5  # noqa: E402
from tuteurs import g5b_texte_lecture_suite as g5b  # noqa: E402
from tuteurs.g5_texte_lecture_banc import BASE, COMPTES, JEU_DEV, JEU_TRAIN, VALEURS, lire_jeu_en_flux  # noqa: E402

DOSSIER = RACINE_POC / "data" / "tuteurs" / "g5b_texte_lecture_suite"
COMPTES_SAUTS = DOSSIER / "comptes_sauts.json"


def _ecrire(numero: int, nom: str, mesure: dict, details: dict) -> None:
    ecrire_mesure("texte", numero, nom, mesure, details)
    print(f"[{numero}] {nom} : {mesure['couverture']} taille {mesure['taille_liste']['médiane']} vide {mesure['liste_vide']:.3f}", flush=True)


# ── 1. le classeur par saut ──

def compter_sauts() -> g5b.ModeleSauts:
    modele = g5b.ModeleSauts()
    t0 = time.time()
    n = 0
    for q in lire_jeu_en_flux(JEU_TRAIN):
        modele.ajouter(q["question"], g5b.suite_de_relations(q["evidences"], q["type"]))
        n += 1
    DOSSIER.mkdir(parents=True, exist_ok=True)
    COMPTES_SAUTS.write_text(json.dumps({"questions": n, "durée_s": round(time.time() - t0), **modele.vers_json()}, ensure_ascii=False))
    print(f"comptes : {n} questions en {time.time() - t0:.0f} s → {COMPTES_SAUTS}", flush=True)
    return modele


def mesurer_sauts(args) -> None:
    if not COMPTES_SAUTS.exists() or args.recompter:
        compter_sauts()
    modele = g5b.ModeleSauts.depuis_json(json.loads(COMPTES_SAUTS.read_text(encoding="utf-8")))
    bayes_g5 = g5.Bayes.depuis_json(json.loads(COMPTES.read_text(encoding="utf-8"))["question"])
    questions = json.loads(JEU_DEV.read_text(encoding="utf-8"))
    # la suite complète
    exemples = [Exemple({"question": q["question"], "modele": modele, "bayes": bayes_g5}, g5b.suite_de_relations(q["evidences"], q["type"]),
                        f"2Wiki dev q {k} ({q['type']})") for k, q in enumerate(questions)]
    tuteurs = {"tuteur (saut sachant la relation précédente)": g5b.tuteur_suite_relations,
               "témoin : saut sachant son numéro seulement": g5b.temoin_suite_rang,
               "témoin : classeur sans ordre de G5": g5b.temoin_suite_ensemble_g5,
               "témoin naïf : suites du train par fréquence": g5b.temoin_suite_frequence}
    details: dict = {"jeu": "2Wiki dev, 12 576 questions ; comptes : 2Wiki train (167 454 questions)",
                     "attendu": "la suite des relations, saut par saut (suite_de_relations)", "par type": {}}
    resultats = {}
    for nom, t in tuteurs.items():
        resultats[nom] = couverture(t, exemples)
        print(f"  {nom} : {resultats[nom]['couverture']} taille {resultats[nom]['taille_liste']['médiane']}", flush=True)
    types = sorted({q["type"] for q in questions})
    for ty in types:
        exs = [e for e, q in zip(exemples, questions) if q["type"] == ty]
        details["par type"][ty] = {nom: couverture(t, exs) for nom, t in tuteurs.items()}
        print(f"  {ty} ({len(exs)}) : " + " · ".join(f"{nom.split(' ')[0]} {details['par type'][ty][nom]['couverture']}" for nom in tuteurs),
              flush=True)
    for nom in list(tuteurs)[1:]:
        details[nom] = resultats[nom]
    details["témoin"] = resultats["témoin naïf : suites du train par fréquence"]
    # le tuteur d'un saut, la relation précédente donnée (celle du corrigé)
    par_saut = defaultdict(list)
    par_saut_rang = defaultdict(list)
    for q, ex in zip(questions, exemples):
        suite = ex.attendu
        for k, (p, r) in enumerate(zip((g5b.DEBUT,) + suite, suite + (g5b.FIN,))):
            cle = f"saut {k + 1}" if r != g5b.FIN else "fin"
            ctx = {"question": q["question"], "precedente": p, "modele": modele, "rang": k}
            par_saut[cle].append(Exemple(ctx, r))
            par_saut_rang[cle].append(Exemple(ctx, r))
    details["un saut, relation précédente du corrigé"] = {
        cle: {"tuteur": couverture(g5b.tuteur_relation_saut, exs), "témoin (numéro du saut)": couverture(g5b.temoin_relation_rang, exs)}
        for cle, exs in par_saut.items()}
    for cle, d in details["un saut, relation précédente du corrigé"].items():
        print(f"  {cle} : tuteur {d['tuteur']['couverture']} · témoin {d['témoin (numéro du saut)']['couverture']}", flush=True)
    # échecs typiques
    echecs = Counter()
    exemples_echecs = []
    for q, ex in zip(questions, exemples):
        opts = sorted(g5b.tuteur_suite_relations(ex.contexte), key=lambda o: -o.score)
        if opts and opts[0].valeur != ex.attendu:
            echecs[(" → ".join(ex.attendu), " → ".join(opts[0].valeur))] += 1
            if len(exemples_echecs) < 30:
                exemples_echecs.append({"question": q["question"], "attendu": ex.attendu, "rendu": [(o.valeur, round(o.score, 3)) for o in opts[:5]]})
    details["échecs les plus fréquents (attendu, rendu en tête)"] = [[a, b, n] for (a, b), n in echecs.most_common(25)]
    details["exemples d'échecs"] = exemples_echecs
    _ecrire(103, "suite des relations demandées par une question (classeur par saut)", resultats["tuteur (saut sachant la relation précédente)"],
            details)


# ── 2. les alertes ──

SIGNAUX = DOSSIER / "signaux_dev.jsonl"
CATEGORIES = ("écrit faux", "juste ambigu", "juste non lu", "juste et lu")


def categorie(v: dict) -> str:
    """La catégorie du banc d'un fait écrit : « écrit faux », ou le verdict strict d'un « écrit juste ». Exemple : Arshad Khan / country
    of citizenship, [pakistan 2, australia 2], la preuve dit Pakistan → « juste ambigu »."""
    return "écrit faux" if v["verdict"] == "écrit faux" else (v.get("strict") or "juste et lu")


def contexte_de_fait(v: dict, questions: list[dict], lecteur) -> dict:
    """Le contexte d'un tuteur de valeur pour une ligne de `valeurs_dev.jsonl` (comme `g5_texte_lecture_banc.exemples_de_valeur`)."""
    from ingestion.entites import forme_du_titre
    from mesures.banc_extracteur import titres_apparentes
    q = questions[v["q"]]
    propres = [t for t, _ in q["context"] if forme_du_titre(t) == forme_du_titre(v["sujet"])] + titres_apparentes(v["sujet"], q)
    valeurs = [{k: x[k] for k in ("id", "compte", "evenements", "nom")} for x in v["valeurs"]]
    return {"relation": v["relation"], "sujets": v["sujets"], "valeurs": valeurs, "titres_propres": propres, "lecteur": lecteur}


def calculer_signaux(questions, lecteur) -> list[dict]:
    """Les signaux de chaque fait écrit du dev (une ligne par fait, écrite dans `signaux_dev.jsonl`), avec ce que la politique ferait."""
    sortie = []
    t0 = time.time()
    with open(VALEURS, encoding="utf-8") as f:
        for ligne in f:
            v = json.loads(ligne)
            if v.get("verdict") not in ("écrit juste", "écrit faux") or not v.get("valeurs"):
                continue
            ctx = contexte_de_fait(v, questions, lecteur)
            sig = g5b.signaux_de_verification(ctx)
            justes = {x["id"] for x in v["valeurs"] if x["juste"]}
            confirmee = g5b.lecture_avec_politique(ctx, alerte=True) if v["relation"] in g5.INVERSES else None
            sortie.append({"q": v["q"], "f": v["f"], "relation": v["relation"], "sujet": v["sujet"], "objet": v["objet"],
                           "catégorie": categorie(v), "signaux": sig,
                           "tête": g5b.tete_par_compte(ctx), "confirmée": confirmee, "justes": sorted(justes),
                           "valeurs": [(x["nom"], x["compte"], bool(x["juste"])) for x in v["valeurs"]][:6]})
            if len(sortie) % 5000 == 0:
                print(f"  {len(sortie)} faits, {time.time() - t0:.0f} s", flush=True)
    DOSSIER.mkdir(parents=True, exist_ok=True)
    with open(SIGNAUX, "w", encoding="utf-8") as f:
        for s in sortie:
            f.write(json.dumps(s, ensure_ascii=False) + "\n")
    return sortie


def _prf(alertes: list[bool], vrais: list[bool]) -> dict:
    tp = sum(a and b for a, b in zip(alertes, vrais))
    na, nv = sum(alertes), sum(vrais)
    return {"alertes": na, "cibles": nv, "trouvées": tp, "précision": tp / na if na else 0.0, "rappel": tp / nv if nv else 0.0}


def mesurer_alertes(args) -> None:
    import takalaya
    questions = json.loads(JEU_DEV.read_text(encoding="utf-8"))
    if SIGNAUX.exists() and not args.recompter:
        faits = [json.loads(x) for x in SIGNAUX.read_text(encoding="utf-8").splitlines()]
    else:
        base = takalaya.Archive.open(str(BASE))
        lecteur = g5.LecteurTakalaya(base)
        faits = calculer_signaux(questions, lecteur)
    print(f"{len(faits)} faits écrits ; catégories {Counter(f['catégorie'] for f in faits)}", flush=True)
    details: dict = {"jeu": "2Wiki dev, faits de preuve écrits (valeurs_dev.jsonl de G5 = banc canonique8)", "base": BASE.name,
                     "partage": "table réglée sur les questions de rang pair, mesurée sur celles de rang impair ; « deux moitiés croisées » = "
                                "chaque moitié jugée par la table de l'autre"}

    def mal_lu(f):
        return f["catégorie"] != "juste et lu"
    resultats = {}
    for variante, avec_egalite in (("trois signaux", False), ("trois signaux + égalité en tête", True)):
        tables = {}
        for moitie, parite in (("réglage", 0), ("mesure", 1)):
            tables[moitie] = g5b.regler_table([(g5b.cle_de_signaux(f["signaux"], avec_egalite), mal_lu(f)) for f in faits if f["q"] % 2 == parite])
        # le seuil : réglé sur la moitié de réglage (meilleur F1 des « mal lus »), parmi les valeurs de la table
        regl = [f for f in faits if f["q"] % 2 == 0]
        scores_r = [tables["réglage"]["cases"][g5b.cle_de_signaux(f["signaux"], avec_egalite)] for f in regl]
        meilleur = (0.0, 1.0)
        for s in sorted(set(scores_r)):
            p = _prf([x >= s for x in scores_r], [mal_lu(f) for f in regl])
            f1 = 2 * p["précision"] * p["rappel"] / max(1e-9, p["précision"] + p["rappel"])
            if f1 > meilleur[0]:
                meilleur = (f1, s)
        seuil = meilleur[1]
        r: dict = {"seuil (réglé)": seuil, "table (moitié de réglage)": {c: {"part mal lus": round(p, 4), "faits, mal lus": tables["réglage"]["effectifs"][c]}
                                                                       for c, p in sorted(tables["réglage"]["cases"].items(), key=lambda x: -x[1])}}
        for nom, jeu, table in (("moitié mesure", [f for f in faits if f["q"] % 2 == 1], tables["réglage"]),
                                ("deux moitiés croisées", faits, None)):
            alertes, exemples = [], []
            for f in jeu:
                t = table or tables["mesure" if f["q"] % 2 == 0 else "réglage"]
                ctx = {"table": t, "signaux": f["signaux"], "avec_egalite": avec_egalite}
                score = t["cases"].get(g5b.cle_de_signaux(f["signaux"], avec_egalite), t["globale"])
                alertes.append(score >= seuil)
                exemples.append(Exemple(ctx, "vérifier" if mal_lu(f) else "accepter"))
            r[nom] = {"faits": len(jeu), "faits en alerte": sum(alertes), "part en alerte": sum(alertes) / len(jeu),
                      "couverture (vérifier / accepter juste à 1)": couverture(g5b.tuteur_verification, exemples)["couverture"]["1"]}
            for cible in ("mal lu (faux, ambigu, non lu)",) + CATEGORIES[:3]:
                vrais = [mal_lu(f) if cible.startswith("mal lu") else f["catégorie"] == cible for f in jeu]
                r[nom][cible] = _prf(alertes, vrais)
            if nom == "deux moitiés croisées":
                r["_alertes"] = alertes
        resultats[variante] = r
        m = r["moitié mesure"]
        print(f"[{variante}] seuil {seuil:.3f} · mesure : alerte {m['part en alerte']:.3f} · "
              + " · ".join(f"{c} P {m[c]['précision']:.3f} R {m[c]['rappel']:.3f}" for c in ("mal lu (faux, ambigu, non lu)",) + CATEGORIES[:3]),
              flush=True)
    # chaque signal seul (moitié mesure) : part de mal lus quand il est levé
    seuls = {}
    for nom, test in (("conflit", lambda s: s["conflit"] is True), ("inverse confirmée", lambda s: s["inverse"] == "confirmée"),
                      ("inverse autre", lambda s: s["inverse"] == "autre"), ("inverse vide", lambda s: s["inverse"] == "vide"),
                      ("date contredite (parenté)", lambda s: s["date"] == "contredite"),
                      ("date contredite sans alternative", lambda s: s["date"] == "contredite sans alternative"),
                      ("égalité en tête", lambda s: s["égalité"] is True)):
        jeu = [f for f in faits if test(f["signaux"])]
        c = Counter(f["catégorie"] for f in jeu)
        seuls[nom] = {"faits": len(jeu), **{k: c.get(k, 0) for k in CATEGORIES}}
    details["chaque signal (tous les faits)"] = seuls
    # la politique sur le « juste et lu » du banc
    for variante, r in resultats.items():
        alertes = r.pop("_alertes")
        c = Counter()
        exemples_changes = []
        for f, a in zip(faits, alertes):
            base_ok = f["catégorie"] == "juste et lu"
            c["juste et lu (banc)"] += base_ok
            for nom, prendre in (("politique (alerte → confirmée par l'inverse)", a), ("sans alerte (toujours la confirmée)", True)):
                ok = base_ok
                if prendre and f["confirmée"] is not None and sorted(f["confirmée"]) != sorted(f["tête"]):
                    ok = bool(f["confirmée"]) and all(i in set(f["justes"]) for i in f["confirmée"])
                    c[f"{nom} : faits changés"] += 1
                    if nom.startswith("politique") and len(exemples_changes) < 12:
                        exemples_changes.append({"fait": f"{f['sujet']} / {f['relation']} / {f['objet']}", "avant": f["catégorie"],
                                                 "après juste": ok, "valeurs": f["valeurs"]})
                c[f"{nom} : juste et lu"] += ok
                c[f"{nom} : gagnés"] += ok and not base_ok
                c[f"{nom} : perdus"] += base_ok and not ok
        r["politique"] = dict(c)
        r["politique, exemples de faits changés"] = exemples_changes
        print(f"[{variante}] politique : {dict(c)}", flush=True)
    details.update(resultats)
    principal = resultats["trois signaux"]["moitié mesure"]
    mesure = {"exemples": principal["faits"], "couverture": {"1": principal["couverture (vérifier / accepter juste à 1)"], "5": 1.0, "20": 1.0},
              "présent dans la liste": 1.0, "taille_liste": {"médiane": 2, "moyenne": 2, "p95": 2}, "liste_vide": 0.0}
    details["témoin"] = {"définition": "toujours « accepter » (ce que fait le lecteur aujourd'hui)",
                         "couverture": {"1": sum(f["catégorie"] == "juste et lu" for f in faits if f["q"] % 2) / principal["faits"]}}
    _ecrire(114, "faut-il vérifier ce fait ? (conflit, inverse, dates comme alertes)", mesure, details)


# ── 3. les lieux homonymes (cas 15, forme du plan) ──

WIKIDATA = RACINE_POC / "data" / "jeux" / "wikidata" / "wikidata_enwiki.sqlite"
LIEUX_WIKIDATA = DOSSIER / "lieux_wikidata.json"
PROFONDEUR_P131 = 6
SEUIL_CLASSE_DE_LIEU = 3   # une classe Wikidata (P31) est « de lieu » si au moins 3 lieux de naissance, mort ou inhumation du train l'ont


def lieux_de_la_base(base) -> dict[int, str]:
    """Les nœuds de lieu de la base : cibles des liens `lieu_naissance` / `lieu_mort` et parties `lieu` des événements bear, die, bury,
    inter. Rend {id: nom}."""
    roles = [base.vocabulary_id(r) for r in ("lieu_naissance", "lieu_mort")]
    role_lieu = base.vocabulary_id("lieu")
    tetes = {base.id(t) for t in ("bear", "die", "bury", "inter")} - {None}
    sortie: dict[int, str] = {}
    for i in range(base.allocated()):
        try:
            compose = base.is_compound(i)
        except Exception:
            continue
        if compose:
            if base.head(i) in tetes:
                for r, p in base.parts(i):
                    if r == role_lieu and not base.is_compound(p):
                        sortie[p] = base.name(p) or ""
        else:
            for r in roles:
                for c, k in base.links(i, r):
                    if k > 0 and not base.is_compound(c):
                        sortie[c] = base.name(c) or ""
    return sortie


def faits_de_lieu_du_dev(questions: list[dict]) -> list[dict]:
    """Les faits de lieu du dev de 2Wiki dont l'objet a un numéro Wikidata (`evidences_id` ; les comparaisons n'en ont pas).
    Exemple : {q: 7, f: 1, sujet: « Xawery Żuławski », relation: place of birth, mention: « Warsaw », attendu: 270}."""
    sortie = []
    for k, q in enumerate(questions):
        ids = q.get("evidences_id") or []
        for f, (s, r, o) in enumerate(q["evidences"]):
            if r not in g5.LIEUX or f >= len(ids):
                continue
            qo = ids[f][2]
            if not (isinstance(qo, str) and qo.startswith("Q") and qo[1:].isdigit()):
                continue
            sortie.append({"q": k, "f": f, "sujet": s, "relation": r, "mention": o, "attendu": int(qo[1:])})
    return sortie


def extraire_lieux(base, questions) -> dict:
    """Lit Wikidata (lecture seule, `wikidata_enwiki.sqlite`, déjà extrait du dump le 26 octobre) pour toutes les écritures de lieu utiles :
    les lieux de la base et les mentions de lieu du dev. Écrit `lieux_wikidata.json` : {formes: {forme: [q des lieux]}, lieux: {q: {titre,
    faits, pays, regions}}}. Un lieu Wikidata = un élément qui a P131 (« located in the administrative territorial entity ») ou P17
    (« country ») et une classe (P31) vue au moins 3 fois parmi les lieux de naissance, de mort ou d'inhumation du train de 2Wiki."""
    import sqlite3
    t0 = time.time()
    lieux_base = lieux_de_la_base(base)
    print(f"  {len(lieux_base)} lieux dans la base ({time.time() - t0:.0f} s)", flush=True)
    formes_utiles = {g5b.forme_normalisee(n) for n in lieux_base.values() if n}
    formes_utiles |= {g5b.forme_normalisee(f["mention"]) for f in faits_de_lieu_du_dev(questions)}
    cx = sqlite3.connect(f"file:{WIKIDATA}?mode=ro", uri=True)
    formes: dict[str, set[int]] = defaultdict(set)
    for q, forme in cx.execute("select q, forme from nom where sorte in ('L', 'A', 'T')"):
        fn = g5b.forme_normalisee(forme)
        if fn in formes_utiles:
            formes[fn].add(q)
    print(f"  noms lus : {len(formes)} formes utiles trouvées ({time.time() - t0:.0f} s)", flush=True)
    cache_faits: dict[int, dict] = {}

    def faits(q: int) -> dict:
        if q not in cache_faits:
            d = {"p131": [], "p17": [], "p31": [], "n": 0}
            for pid, valeur in cx.execute("select pid, valeur from fait where q = ?", (q,)):
                d["n"] += 1
                if pid in (131, 17, 31) and valeur.isdigit():
                    d[{131: "p131", 17: "p17", 31: "p31"}[pid]].append(int(valeur))
            cache_faits[q] = d
        return cache_faits[q]

    def titre(q: int) -> str:
        r = cx.execute("select titre from entite where q = ?", (q,)).fetchone()
        if r and r[0]:
            return r[0]
        r = cx.execute("select forme from nom where q = ? and sorte = 'L' limit 1", (q,)).fetchone()
        return r[0] if r else f"Q{q}"
    # les classes de lieu : les P31 des lieux de naissance, de mort, d'inhumation du TRAIN de 2Wiki (evidences_id), vues au moins 3 fois ;
    # sans ce filtre, « Edinburgh » offrait l'aéroport, « Leicester » le club de football, « Chinese » la langue (tous ont P17)
    classes: Counter = Counter()
    vus_train: set[int] = set()
    for k, qt in enumerate(lire_jeu_en_flux(JEU_TRAIN)):
        for (s, r, o), ids in zip(qt["evidences"], qt.get("evidences_id") or []):
            qo = ids[2] if len(ids) > 2 else None
            if r in g5.LIEUX and isinstance(qo, str) and qo[1:].isdigit() and int(qo[1:]) not in vus_train:
                vus_train.add(int(qo[1:]))
                classes.update(set(faits(int(qo[1:]))["p31"]))
    classes_de_lieu = {c for c, n in classes.items() if n >= SEUIL_CLASSE_DE_LIEU}
    print(f"  classes de lieu : {len(classes_de_lieu)} classes vues ≥ {SEUIL_CLASSE_DE_LIEU} fois sur {len(vus_train)} lieux du train "
          f"({time.time() - t0:.0f} s)", flush=True)
    lieux: dict[int, dict] = {}
    for forme, qs in formes.items():
        for q in qs:
            if q in lieux:
                continue
            d = faits(q)
            if not (d["p131"] or d["p17"]) or not (set(d["p31"]) & classes_de_lieu):
                continue
            regions, pays = set(), set(d["p17"])
            frontiere, vus = list(d["p131"]), set()
            for _ in range(PROFONDEUR_P131):
                suivante = []
                for e in frontiere:
                    if e in vus:
                        continue
                    vus.add(e)
                    fe = faits(e)
                    pays |= set(fe["p17"])
                    if e not in fe["p17"]:
                        regions.add(e)
                    suivante.extend(fe["p131"])
                frontiere = suivante
            regions -= pays
            lieux[q] = {"titre": titre(q), "faits": d["n"],
                        "pays": sorted({n for p in pays for n in g5b.noms_d_un_englobant(titre(p))}),
                        "regions": sorted({n for r in regions for n in g5b.noms_d_un_englobant(titre(r))})}
    sortie = {"formes": {f: sorted(q for q in qs if q in lieux) for f, qs in formes.items() if any(q in lieux for q in qs)},
              "classes de lieu": sorted(classes_de_lieu),
              "lieux": {str(q): v for q, v in lieux.items()},
              "lieux de la base": {str(i): n for i, n in lieux_base.items()}, "durée_s": round(time.time() - t0)}
    DOSSIER.mkdir(parents=True, exist_ok=True)
    LIEUX_WIKIDATA.write_text(json.dumps(sortie, ensure_ascii=False))
    print(f"  {len(lieux)} lieux Wikidata, {len(sortie['formes'])} formes → {LIEUX_WIKIDATA} ({time.time() - t0:.0f} s)", flush=True)
    return sortie


def contexte_de_lieux(lecteur, sujets: list[int], relation: str, donnees: dict) -> dict[str, float]:
    """Les noms de lieux que les AUTRES faits de la personne donnent, dans la base : ses autres lieux (naissance, mort, inhumation) et leurs
    englobants `dans`, sa nationalité (et son pays canonique) ; puis, pour chaque autre lieu, les englobants de sa lecture la plus notoire
    dans Wikidata (« dallas » → Dallas, Texas, United States). Exemple : un réalisateur mort à « dallas », de nationalité « american » →
    {dallas: 1, united states: 2, dallas county: 1, texas: 1}."""
    from intellect.compose import NATION_VERS_ETAT, pays_canonique
    b = lecteur.base
    c: Counter = Counter()
    for rel in ("country of citizenship",) + g5.LIEUX:
        if rel == relation:
            continue
        for v, n in lecteur.valeurs(sujets, rel)[:3]:
            if b.is_compound(v):
                continue
            nom = g5b.forme_normalisee(b.name(v) or "")
            if not nom:
                continue
            c[nom] += n
            p = pays_canonique(nom)
            if p:
                c[NATION_VERS_ETAT.get(p, p)] += n
                continue
            if lecteur.role_dans is not None:
                for e, k in sorted(((e, k) for e, k in b.links(v, lecteur.role_dans) if k > 0 and not b.is_compound(e)), key=lambda x: -x[1])[:2]:
                    c[g5b.forme_normalisee(b.name(e) or "")] += n
            cands = [donnees["lieux"][str(q)] for q in donnees["formes"].get(nom, [])]
            if cands:
                notoire = max(cands, key=lambda x: x["faits"])
                for e in notoire["regions"] + notoire["pays"]:
                    c[e] += 0.5 * n
    return dict(c)


def mesurer_lieux(args) -> None:
    import takalaya
    questions = json.loads(JEU_DEV.read_text(encoding="utf-8"))
    base = takalaya.Archive.open(str(BASE))
    if LIEUX_WIKIDATA.exists() and not args.recompter:
        donnees = json.loads(LIEUX_WIKIDATA.read_text(encoding="utf-8"))
    else:
        donnees = extraire_lieux(base, questions)
    formes, lieux = donnees["formes"], donnees["lieux"]
    # (a) les lieux homonymes de la base et leurs englobants
    role_dans = base.vocabulary_id("dans")
    c = Counter()
    exemples_sans = []
    for i, nom in donnees["lieux de la base"].items():
        i = int(i)
        n = len(formes.get(g5b.forme_normalisee(nom), []))
        a_dans = any(k > 0 for _, k in base.links(i, role_dans))
        c["lieux de la base"] += 1
        c["lieux de la base sans englobant"] += not a_dans
        c["reconnus dans Wikidata (≥ 1 lieu de ce nom)"] += n >= 1
        if n >= 2:
            c["homonymes (≥ 2 lieux Wikidata de ce nom)"] += 1
            c["homonymes sans englobant"] += not a_dans
            if not a_dans and len(exemples_sans) < 15:
                exemples_sans.append([nom, n, [lieux[str(q)]["titre"] for q in sorted(formes[g5b.forme_normalisee(nom)],
                                                                                      key=lambda q: -lieux[str(q)]["faits"])[:4]]])
    print(f"  base : {dict(c)}", flush=True)
    # (b) le tuteur sur les faits de lieu du dev
    lecteur = g5.LecteurTakalaya(base)
    sujets = {}
    with open(VALEURS, encoding="utf-8") as f:
        for ligne in f:
            v = json.loads(ligne)
            sujets[(v["q"], v["f"])] = v.get("sujets") or []
    exemples = {"réglage": [], "mesure": []}
    cf = Counter()
    for fait in faits_de_lieu_du_dev(questions):
        cf["faits de lieu avec numéro Wikidata"] += 1
        cands = [{"q": int(q), **lieux[str(q)]} for q in formes.get(g5b.forme_normalisee(fait["mention"]), [])]
        if len(cands) < 2:
            continue
        cf["mention homonyme (≥ 2 lieux)"] += 1
        s = sujets.get((fait["q"], fait["f"])) or []
        if not s:
            cf["sujet non résolu dans la base"] += 1
            continue
        ctx = {"candidats": cands, "contexte": contexte_de_lieux(lecteur, s, fait["relation"], donnees)}
        cf["contexte vide"] += not ctx["contexte"]
        exemples["réglage" if fait["q"] % 2 == 0 else "mesure"].append(
            Exemple(ctx, fait["attendu"], f"2Wiki dev q {fait['q']} f {fait['f']} : {fait['sujet']} / {fait['relation']} / {fait['mention']}"))
    print(f"  faits : {dict(cf)}", flush=True)
    # le réglage des poids sur la moitié de rang pair
    grille = {}
    for pp in (0.0, 1.0, 2.0, 3.0, 5.0, 8.0):
        for pr in (0.0, 1.0, 2.0, 3.0, 5.0, 8.0):
            m = couverture(lambda ctx: g5b.tuteur_lieu_homonyme({**ctx, "poids": (1.0, pp, pr)}), exemples["réglage"])
            grille[(pp, pr)] = m["couverture"]["1"]
    meilleur = max(grille, key=lambda k: (grille[k], -k[0] - k[1]))
    print(f"  réglage : meilleur (pays, région) = {meilleur} → {grille[meilleur]:.3f} ; codés {(g5b.POIDS_ACCORD_PAYS, g5b.POIDS_ACCORD_REGION)}"
          f" → {grille.get((g5b.POIDS_ACCORD_PAYS, g5b.POIDS_ACCORD_REGION))}", flush=True)
    details: dict = {"jeu": "2Wiki dev, faits de lieu (naissance, mort, inhumation) dont l'objet a un numéro Wikidata et dont la mention "
                            "désigne au moins deux lieux Wikidata ; moitié de rang impair (mesure)",
                     "données": "poc/data/tuteurs/g5b_texte_lecture_suite/lieux_wikidata.json (P131, P17 lus dans wikidata_enwiki.sqlite)",
                     "base": dict(c), "homonymes sans englobant, exemples": exemples_sans, "faits": dict(cf),
                     "réglage (couverture à 1 sur la moitié de rang pair, poids pays / région)": {f"{k[0]}/{k[1]}": v for k, v in grille.items()},
                     "poids gardés": [1.0, g5b.POIDS_ACCORD_PAYS, g5b.POIDS_ACCORD_REGION]}
    exs = exemples["mesure"]
    m = couverture(g5b.tuteur_lieu_homonyme, exs)
    details["témoin"] = couverture(g5b.temoin_lieu_naif, exs)
    details["témoin (définition)"] = "tous les lieux Wikidata de ce nom, par ordre alphabétique du titre"
    details["ancienneté seule (numéro Q)"] = couverture(g5b.temoin_lieu_anciennete, exs)
    details["nombre de faits Wikidata seul"] = couverture(g5b.temoin_lieu_faits, exs)
    details["pays et région seuls (sans ancienneté)"] = couverture(
        lambda ctx: g5b.tuteur_lieu_homonyme({**ctx, "poids": (1e-6, g5b.POIDS_ACCORD_PAYS, g5b.POIDS_ACCORD_REGION)}), exs)
    # le sous-ensemble qui compte : le bon lieu n'est PAS le sens principal (Paris, Texas)
    durs = [e for e in exs if min(x["q"] for x in e.contexte["candidats"]) != e.attendu]
    details["le bon lieu n'est pas le plus ancien"] = {"exemples": len(durs), "tuteur": couverture(g5b.tuteur_lieu_homonyme, durs),
                                                       "ancienneté seule": couverture(g5b.temoin_lieu_anciennete, durs)}
    gagnes, perdus, cas, rates = 0, 0, [], []
    for e in exs:
        tu = sorted(g5b.tuteur_lieu_homonyme(e.contexte), key=lambda o: -o.score)
        no = sorted(g5b.temoin_lieu_anciennete(e.contexte), key=lambda o: -o.score)
        ok_tu, ok_no = tu[0].valeur == e.attendu, no[0].valeur == e.attendu

        def lisible():
            return {"fait": e.provenance, "rendu": [(lieux[str(o.valeur)]["titre"], round(o.score, 2)) for o in tu[:5]],
                    "attendu": lieux.get(str(e.attendu), {}).get("titre", f"Q{e.attendu} (pas un lieu de ce nom)"),
                    "contexte": dict(sorted(e.contexte["contexte"].items(), key=lambda x: -x[1])[:8])}
        gagnes += ok_tu and not ok_no
        perdus += ok_no and not ok_tu
        if ok_tu and not ok_no and len(cas) < 10:
            cas.append(lisible())
        if not ok_tu and len(rates) < 25:
            rates.append(lisible())
    details["contre l'ancienneté seule"] = {"gagnés": gagnes, "perdus": perdus, "cas gagnés": cas}
    details["échecs du tuteur"] = rates
    print(f"  mesure ({len(exs)}) : tuteur {m['couverture']} · ancienneté {details['ancienneté seule (numéro Q)']['couverture']} · faits "
          f"{details['nombre de faits Wikidata seul']['couverture']} · naïf {details['témoin']['couverture']} · sans ancienneté "
          f"{details['pays et région seuls (sans ancienneté)']['couverture']} · durs {len(durs)} : "
          f"{details['le bon lieu n\'est pas le plus ancien']['tuteur']['couverture']} vs "
          f"{details['le bon lieu n\'est pas le plus ancien']['ancienneté seule']['couverture']} · +{gagnes} −{perdus}", flush=True)
    _ecrire(115, "cohérence des lieux : lieux homonymes départagés par Wikidata P131", m, details)


# ── main ──

def main(argv=None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("quoi", choices=("sauts", "alertes", "lieux"))
    p.add_argument("--recompter", action="store_true")
    args = p.parse_args(argv)
    if args.quoi == "sauts":
        mesurer_sauts(args)
    elif args.quoi == "alertes":
        mesurer_alertes(args)
    else:
        mesurer_lieux(args)


if __name__ == "__main__":
    main()
