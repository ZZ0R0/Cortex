#!/usr/bin/env python3
"""Le banc du groupe G6 (texte, génération et dialogue) : chaque tuteur mesuré sans réseau sur des exemples tenus à part.

    cd poc && ../.venv/bin/python tuteurs/g6_texte_generation_banc.py            # tous les cas
    cd poc && ../.venv/bin/python tuteurs/g6_texte_generation_banc.py --cas 8 26

De quoi on parle. Un tuteur (`g6_texte_generation.py`) rend une liste fermée d'options avec un score ; ce banc rejoue des pas réels et
regarde à quel rang la bonne option arrive (couverture à 1 / 5 / 20) et combien d'options la liste a. Chaque mesure est comparée à un
témoin naïf : la liste sans le tuteur (tout le vocabulaire, toutes les tournures, l'ordre d'entrée, la valeur la plus fréquente…).

Le partage, sans fuite : les tables sont comptées sur le train (jeu de l'interface train, questions du train de 2Wiki, oracle du train) ;
les exemples viennent du test du jeu de l'interface (5 481 paires, articles disjoints du train par le partage 98 / 1 / 1 du jeu V2), du dev
de 2Wiki (12 576 questions) et de l'oracle / des dialogues du dev du modèle d'interaction. Écrit : `poc/data/mesures/tuteurs/texte-<n>.json`
et `poc/data/tuteurs/g6_texte_generation/banc.json` (les cas concrets : contexte, 5 premières options, attendu).
"""

from __future__ import annotations

import argparse
import gzip
import json
import re
import sqlite3
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parent.parent
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from tuteurs import Exemple, Option, couverture, ecrire_mesure  # noqa: E402
from tuteurs import g6_texte_generation as g  # noqa: E402

JEU_TEST = RACINE_POC / "data" / "jeux" / "interface" / "test.jsonl.gz"
SORTIES_MODELE = RACINE_POC / "data" / "mesures" / "interface.test.jsonl"
DEV_2WIKI = RACINE_POC / "data" / "jeux" / "2wiki" / "dev.json"
ORACLE_DEV = RACINE_POC / "data" / "jeux" / "interaction" / "dev.oracle.mondeB.jsonl.gz"
DIALOGUES_DEV = RACINE_POC / "data" / "jeux" / "interaction" / "dev.dialogues.mondeB.jsonl.gz"
WIKIDATA = RACINE_POC / "data" / "jeux" / "wikidata" / "wikidata_enwiki.sqlite"
BASE = RACINE_POC / "data" / "takalaya" / "2wiki-contextes.rkyv"
SORTIE_CAS = g.DOSSIER / "banc.json"
PARTAGE = ("tables : interface train (527 600 paires V2) + questions du train de 2Wiki (non tronquées) + oracle et dialogues du train du "
           "modèle d'interaction ; exemples : test de l'interface, dev de 2Wiki, oracle / dialogues du dev — jamais comptés")


def couverture_par_rang(rangs: list[int | None], taille: int, ks=(1, 5, 20)) -> dict:
    """À quoi ça sert : la couverture d'un témoin dont la liste est immense (tout le vocabulaire) sans la construire à chaque pas.
    Exemple : rangs [1, 3, None], taille 120 000 → couverture à 1 = 1/3, à 5 = 2/3.
    Ce qu'elle fait : le même format que `tuteurs.couverture`, la taille de liste constante."""
    n = len(rangs)
    return {"exemples": n, "couverture": {str(k): sum(1 for r in rangs if r is not None and r <= k) / n if n else 0.0 for k in ks},
            "présent dans la liste": sum(1 for r in rangs if r is not None) / n if n else 0.0,
            "taille_liste": {"médiane": taille, "moyenne": taille, "p95": taille}, "liste_vide": 0.0}


def cas_concret(tuteur, ex: Exemple, n: int = 5) -> dict:
    """Le cas concret d'un tuteur : le contexte (sans les tables), les n premières options et l'attendu."""
    opts = sorted(tuteur(ex.contexte), key=lambda o: -o.score)
    ctx = {k: v for k, v in ex.contexte.items() if k not in ("tables", "admis") and not isinstance(v, g.Valeurs)} \
        if isinstance(ex.contexte, dict) else ex.contexte
    return {"contexte": _jsonable(ctx), "options": [[_jsonable(o.valeur), round(o.score, 4), o.source] for o in opts[:n]],
            "taille": len(opts), "attendu": _jsonable(ex.attendu), "provenance": ex.provenance}


def _jsonable(x):
    if isinstance(x, (list, tuple)):
        return [_jsonable(y) for y in x]
    if isinstance(x, dict):
        return {str(k): _jsonable(v) for k, v in x.items()}
    if isinstance(x, (set, frozenset)):
        return sorted(_jsonable(y) for y in x)
    return x


RESULTATS: dict = {}


def enregistrer(numero: int, nom: str, mesure: dict, temoin: dict, details: dict, concret: dict | None) -> None:
    """Écrit la mesure (format commun) avec le témoin dans les détails, et garde le cas concret pour le rapport."""
    details = {"témoin": temoin, "partage": PARTAGE, **details}
    ecrire_mesure("texte", numero, nom, mesure, details)
    RESULTATS[str(numero)] = {"nom": nom, "mesure": mesure, "témoin": temoin, "détails": details, "cas concret": concret}
    c, t = mesure["couverture"], temoin.get("couverture", {})
    print(f"texte-{numero} {nom} : n={mesure['exemples']} à 1/5/20 = {c.get('1', 0):.3f}/{c.get('5', 0):.3f}/{c.get('20', 0):.3f} "
          f"taille médiane {mesure['taille_liste']['médiane']} ; témoin {t.get('1', 0):.3f}/{t.get('5', 0):.3f}/{t.get('20', 0):.3f} "
          f"taille {temoin.get('taille_liste', {}).get('médiane')}", flush=True)


def paires_test():
    """Les paires du test de l'interface (sans question : le jeu V2)."""
    for x in g.charger_jsonl(JEU_TEST):
        yield x


# ───────────────────────────────────────────── cas 6 ─────────────────────────────────────────────


def cas_6() -> None:
    exemples, exemples_temoin, phrases, phrases_justes = [], [], 0, 0
    for p in paires_test():
        faits = [tuple(f) for f in p["faits"]]
        V = g.Valeurs(faits)
        ordre = g.ordre_des_faits(faits, V.etendues(g.jetons(p["sortie"])), V.sujet)
        if len(ordre) < 2:
            continue
        phrases += 1
        juste = True
        for i in range(len(ordre) - 1):
            ctx = {"restants": ordre[i:], "dits": ordre[:i], "sujet": V.sujet}
            ex = Exemple(ctx, ordre[i], f"interface test, {p['titre']}")
            exemples.append(ex)
            opts = g.tuteur_faits_a_dire(ctx)
            if max(opts, key=lambda o: o.score).valeur != ordre[i]:
                juste = False
            # témoin : l'ordre d'entrée (les faits de l'entrée sont tirés au sort par le jeu)
            exemples_temoin.append(Exemple({"restants": [f for f in faits if f in ordre[i:]]}, ordre[i]))
        phrases_justes += juste
    m = couverture(g.tuteur_faits_a_dire, exemples)
    t = couverture(lambda c: [Option(f, -k, "état") for k, f in enumerate(c["restants"])], exemples_temoin)
    concret = next((cas_concret(g.tuteur_faits_a_dire, e) for e in exemples if len(e.contexte["restants"]) >= 4 and not e.contexte["dits"]), None)
    enregistrer(6, "faits à dire, dans l'ordre", m, t,
                {"phrases": phrases, "phrases dont tout l'ordre est rendu au rang 1": phrases_justes,
                 "jeu": "test de l'interface, phrases dont au moins deux objets sont écrits à des places distinctes"}, concret)


# ───────────────────────────────────────────── cas 7 ─────────────────────────────────────────────


def cas_7() -> None:
    T = g.tables()
    exemples = []
    for p in paires_test():
        if len(p["faits"]) != 1:
            continue
        f = tuple(p["faits"][0])
        V = g.Valeurs([f])
        attendu = g.gabarit_de_phrase(g.jetons(p["sortie"]), V, f)
        if attendu:
            exemples.append(Exemple({"relation": f[1]}, attendu, f"interface test, {p['titre']}"))
    m = couverture(g.tuteur_gabarit_relation, exemples)
    tous = Counter()
    for c in T["gabarits"].values():
        tous.update(c)
    rang = {x: i + 1 for i, (x, _) in enumerate(tous.most_common())}
    t = couverture_par_rang([rang.get(e.attendu) for e in exemples], len(rang))
    # le gabarit écrit à la main seul, au rang 1
    main = sum(1 for e in exemples if g.gabarit_ecrit(e.contexte["relation"]) == e.attendu) / max(1, len(exemples))
    m_sans_k = couverture(lambda c: g.tuteur_gabarit_relation({**c, "k": 10 ** 6}), exemples)
    concret = next((cas_concret(g.tuteur_gabarit_relation, e) for e in exemples if e.contexte["relation"] == "director"), None)
    enregistrer(7, "gabarit de phrase d'une relation (phrase d'un fait)", m, t,
                {"gabarit écrit à la main au rang 1": main, "sans borne k (toutes les tournures vues)": m_sans_k,
                 "jeu": "test de l'interface, phrases d'un seul fait dont l'objet est écrit"}, concret)
    # 7 b : le fragment devant l'objet, dans toutes les phrases
    exemples = []
    for p in paires_test():
        faits = [tuple(f) for f in p["faits"]]
        V = g.Valeurs(faits)
        js = g.jetons(p["sortie"])
        et = V.etendues(js)
        for f in faits:
            frag = g.fragment_devant(js, et, f[2])
            if frag is not None:
                exemples.append(Exemple({"relation": f[1]}, frag, f"interface test, {p['titre']}"))
    m = couverture(g.tuteur_fragment_relation, exemples)
    tous = Counter()
    for c in T["fragments"].values():
        tous.update(c)
    rang = {x: i + 1 for i, (x, _) in enumerate(tous.most_common())}
    t = couverture_par_rang([rang.get(e.attendu) for e in exemples], len(rang))
    concret = next((cas_concret(g.tuteur_fragment_relation, e) for e in exemples if e.contexte["relation"] == "place of birth"), None)
    RESULTATS.setdefault("7b", {})
    ecrire_mesure("texte", 107, "gabarit d'une relation, fragment devant l'objet (cas 7 b)", m, {"témoin": t, "partage": PARTAGE})
    RESULTATS["7b"] = {"nom": "fragment devant l'objet", "mesure": m, "témoin": t, "cas concret": concret}
    c = m["couverture"]
    print(f"texte-7b fragment : n={m['exemples']} {c['1']:.3f}/{c['5']:.3f}/{c['20']:.3f} taille {m['taille_liste']['médiane']} ; "
          f"témoin {t['couverture']['1']:.3f}/{t['couverture']['5']:.3f}/{t['couverture']['20']:.3f} taille {len(rang)}", flush=True)


# ───────────────────────────────────────────── cas 8 ─────────────────────────────────────────────


def permises(V: g.Valeurs, admis: set[str], prefixe: list[str], coherent: bool = False) -> set[str]:
    """L'ensemble des options du cas 8 sans leurs scores (pour juger vite si un mot écrit était dans la liste)."""
    if coherent:
        ok = g.valeurs_atteignables(V, {v for _, _, _, v, _ in V.etendues(prefixe)})
        s = set(admis) | {g.FIN} | {f[0][0] for f in V.formes if f[1] in ok}
    else:
        s = set(admis) | {g.FIN} | {f[0][0] for f in V.formes}
    s |= {j for j, _ in V.suite_en_cours(prefixe)}
    return s


def categorie_d_invention(texte: str) -> str:
    """La sorte d'une invention trouvée par la relecture : « genre non donné : sister » → genre non donné ; « A | r | B » → fait lu."""
    if " : " in texte:
        return texte.split(" : ", 1)[0]
    if texte.count(" | ") == 2:
        return "fait lu par le lecteur V2"
    # un mot seul : un nom propre, un nombre ou une date de la phrase qui ne vient d'aucune valeur de l'entrée (`relire_mots`)
    return "nom ou nombre hors de l'entrée"


def cas_8(max_phrases: int | None = None) -> None:
    T = g.tables()
    rang_uni = {w: i + 1 for i, (w, _) in enumerate(T["mots"].most_common())}
    exemples, rangs_temoin = [], []
    hors_ref = 0
    n_ref = 0
    for k, p in enumerate(paires_test()):
        if max_phrases and k >= max_phrases:
            break
        faits = [tuple(f) for f in p["faits"]]
        V = g.Valeurs(faits)
        admis = g._mots_admis({r for _, r, _ in faits}, None)
        js = g.jetons(p["sortie"])
        n_ref += 1
        dehors = False
        for i in range(len(js) + 1):
            att = js[i].lower() if i < len(js) else g.FIN
            ctx = {"faits": faits, "prefixe": js[:i], "valeurs": V, "admis": admis}
            exemples.append(Exemple(ctx, att, f"interface test, {p['titre']}, jeton {i}"))
            rangs_temoin.append(rang_uni.get(att))
            if att not in permises(V, admis, js[:i]):
                dehors = True
        hors_ref += dehors
    t0 = time.time()
    m = couverture(g.tuteur_mot_suivant, exemples)
    duree = time.time() - t0
    m_c = couverture(lambda c: g.tuteur_mot_suivant({**c, "cohérent": True}), exemples)
    hors_ref_c = 0
    for p in paires_test():
        if max_phrases and n_ref and hors_ref_c > n_ref:
            break
        faits = [tuple(f) for f in p["faits"]]
        V = g.Valeurs(faits)
        admis = g._mots_admis({r for _, r, _ in faits}, None)
        js = g.jetons(p["sortie"])
        hors_ref_c += any(js[i].lower() not in permises(V, admis, js[:i], True) for i in range(len(js)))
    t = couverture_par_rang(rangs_temoin, len(rang_uni))
    # les phrases du modèle (première du faisceau) : les inventions sont-elles hors de la liste ?
    par_cat = defaultdict(lambda: [0, 0])
    inv, inv_bloq, propres, propres_bloq = 0, 0, 0, 0
    par_cat_c = defaultdict(lambda: [0, 0])
    inv_bloq_c, propres_bloq_c = 0, 0
    exemples_bloques = []
    for x in g.charger_jsonl(SORTIES_MODELE):
        e = g.lire_entree(x["entree"])
        faits = e["faits"]
        V = g.Valeurs(faits)
        admis = g._mots_admis({r for _, r, _ in faits}, None)
        js = g.jetons(x["premiere"])
        dehors = [js[i] for i in range(len(js)) if js[i].lower() not in permises(V, admis, js[:i])]
        dehors_c = [js[i] for i in range(len(js)) if js[i].lower() not in permises(V, admis, js[:i], True)]
        if x["inventions_premiere"]:
            inv += 1
            inv_bloq += bool(dehors)
            inv_bloq_c += bool(dehors_c)
            for c in {categorie_d_invention(s) for s in x["inventions_premiere"]}:
                par_cat_c[c][0] += 1
                par_cat_c[c][1] += bool(dehors_c)
            for c in {categorie_d_invention(s) for s in x["inventions_premiere"]}:
                par_cat[c][0] += 1
                par_cat[c][1] += bool(dehors)
            if dehors and len(exemples_bloques) < 8:
                exemples_bloques.append({"phrase": x["premiere"], "inventions": x["inventions_premiere"], "mots hors liste": dehors})
        elif x.get("premiere_verifiee"):
            propres += 1
            propres_bloq += bool(dehors)
            propres_bloq_c += bool(dehors_c)
    concret = None
    for e in exemples:
        if e.contexte["prefixe"][-2:] == ["was", "born"]:
            concret = cas_concret(g.tuteur_mot_suivant, e, 8)
            break
    enregistrer(8, "mot suivant de la phrase générée", m, t, {
        "jeu": "test de l'interface, chaque jeton des phrases de référence (et la fin de phrase)",
        "durée de la mesure (s)": round(duree, 1),
        "références qui ont un jeton hors de la liste": [hors_ref, n_ref],
        "inventions de la première phrase du faisceau": inv,
        "dont au moins un mot hors de la liste (bloquées avant l'écriture)": inv_bloq,
        "par sorte d'invention [phrases, bloquées]": {k: v for k, v in sorted(par_cat.items(), key=lambda kv: -kv[1][0])},
        "premières phrases vérifiées sans invention": propres,
        "dont un mot hors de la liste (refus à tort)": propres_bloq,
        "variante cohérente (une valeur ne commence que rattachée par un fait à ce qui est écrit)": {
            "couverture": m_c, "références qui ont un jeton hors de la liste": hors_ref_c,
            "inventions bloquées": inv_bloq_c, "par sorte [phrases, bloquées]": {k: v for k, v in sorted(par_cat_c.items(), key=lambda kv: -kv[1][0])},
            "premières phrases propres refusées à tort": propres_bloq_c},
        "inventions bloquées, exemples": exemples_bloques}, concret)


# ───────────────────────────────────────────── cas 9 ─────────────────────────────────────────────


class Sexes:
    """Le sexe d'une personne nommée, lu dans Wikidata (P21 : Q6581097 male, Q6581072 female) par son titre d'article."""

    def __init__(self) -> None:
        self.c = sqlite3.connect(f"file:{WIKIDATA}?mode=ro", uri=True)
        self.cache: dict[str, str | None] = {}

    def __call__(self, titre: str) -> str | None:
        if titre not in self.cache:
            r = self.c.execute("select q from titre_unique where forme = ?", (titre,)).fetchone()
            sexe = None
            if r:
                v = self.c.execute("select valeur from fait where q = ? and pid = 21", r).fetchone()
                sexe = {"6581097": "masculin", "6581072": "féminin"}.get(v[0]) if v else None
            self.cache[titre] = sexe
        return self.cache[titre]


MOTS_D_ACCORD_SUJET = frozenset({"actor", "actress", "waiter", "waitress", "businessman", "businesswoman", "sportsman", "sportswoman",
                                 "chairman", "chairwoman", "king", "queen", "prince", "princess", "duke", "duchess", "count", "countess",
                                 "emperor", "empress", "himself", "herself"})


def cas_9() -> None:
    sexes = Sexes()
    exemples = []
    personnes, avec_sexe = 0, 0
    for p in paires_test():
        js = g.jetons(p["sortie"])
        candidats = []
        if js and js[0].lower() in ("he", "she"):
            candidats.append((0, js[0].lower()))
        candidats += [(i, j.lower()) for i, j in enumerate(js) if j.lower() in MOTS_D_ACCORD_SUJET]
        rels = {r for _, r, _ in p["faits"]}
        if "occupation" in rels or "date of birth" in rels or candidats:
            personnes += 1
            sexe = sexes(p["titre"])
            avec_sexe += sexe is not None
        if not candidats:
            continue
        sexe = sexes(p["titre"])
        if sexe is None:
            continue
        for i, mot in candidats:
            neutre = g.FORME_GENREE[mot][0]
            exemples.append(Exemple({"mot": neutre, "sexe": sexe, "référent": p["titre"]}, mot, f"interface test, {p['titre']}, jeton {i}"))
    m = couverture(g.tuteur_accord, exemples)
    t = couverture(lambda c: [Option(g.FORME_GENREE[c["mot"]][0], 1.0, "schéma"), Option(g.FORME_GENREE[c["mot"]][1], 0.5, "schéma")],
                   exemples)
    sans_fait = couverture(lambda c: g.tuteur_accord({**c, "sexe": None}), exemples)
    # les inventions « genre non donné » de la première phrase du faisceau : le mot serait-il juste si le sexe était donné ?
    inv, justes, inconnus = 0, 0, 0
    exemples_inv = []
    for x in g.charger_jsonl(SORTIES_MODELE):
        mots = [s.split(" : ", 1)[1] for s in x["inventions_premiere"] if s.startswith("genre non donné")]
        if not mots:
            continue
        e = g.lire_entree(x["entree"])
        personnes_faits = {s for s, r, o in e["faits"]} | {o for s, r, o in e["faits"] if r in ("child", "sibling", "spouse", "father",
                                                                                                 "mother", "parent")}
        sx = {pp: sexes(pp) for pp in personnes_faits}
        for mot in mots:
            inv += 1
            genre = "masculin" if mot in {m for m, _, _ in g.GENRES} else "féminin"
            if all(v is None for v in sx.values()):
                inconnus += 1
            elif genre in sx.values():
                justes += 1
            if len(exemples_inv) < 5:
                exemples_inv.append({"phrase": x["premiere"], "mot": mot, "sexes": sx})
    concret = next((cas_concret(g.tuteur_accord, e) for e in exemples if e.attendu == "actress"), None)
    enregistrer(9, "accord au sexe du référent", m, t, {
        "jeu": "test de l'interface : « He/She » en tête de phrase et noms de métier ou de titre accordés (actor/actress, king/queen…), "
               "sexe du sujet lu dans Wikidata (P21)",
        "témoin": "toujours la forme masculine", "tuteur sans fait de sexe (le neutre devant)": sans_fait,
        "phrases de personnes / avec sexe connu dans Wikidata": [personnes, avec_sexe],
        "inventions « genre non donné » (première phrase du faisceau)": inv,
        "dont le mot serait juste si le sexe des personnes des faits était donné (borne haute)": justes,
        "dont aucune personne des faits n'a de sexe dans Wikidata": inconnus, "exemples d'inventions": exemples_inv}, concret)


# ───────────────────────────────────────────── cas 10 ─────────────────────────────────────────────


def cas_10() -> None:
    from intellect.requetes import Session, charger_executeur
    _, ex = charger_executeur(BASE, RACINE_POC / "data" / "corpus" / "2wiki-contextes", archive=True, natures=True)
    dev = {q["_id"]: q for q in json.load(open(DEV_2WIKI, encoding="utf-8"))}
    exemples, categories = [], Counter()
    exemples_q = []
    for traj in g.charger_jsonl(ORACLE_DEV):
        q = dev.get(traj["_id"])
        if not q:
            continue
        for requete, resultat in traj.get("appels", []):
            if not requete.startswith("resolve") or resultat.count("#") < 2:
                continue
            texte = requete.split(None, 1)[1]
            cands = g.lire_resultat(resultat)
            # la preuve de 2Wiki dont le sujet est ce nom : la relation demandée et la bonne valeur
            preuve = next(((s, r, o) for s, r, o in q["evidences"] if g.cle(s) in g.cle(texte) or g.cle(texte) in g.cle(s)), None)
            if not preuve:
                categories["pas de preuve pour ce nom"] += 1
                continue
            s_, rel, o = preuve
            candidats = []
            for i, nom, _, _ in cands:
                session = Session()
                ex.executer(requete, session)          # un id ne se cite qu'après avoir été lu dans la conversation
                r = ex.executer(f"follow #{i} {rel}", session)
                vals = [(v[0], v[1], v[2]) for v in g.lire_resultat(r.texte)]
                if r.erreur:
                    categories["erreur de follow : " + r.erreur] += 1
                candidats.append((i, nom, vals))
            justes = [i for i, nom, vals in candidats if vals and g.meme_reponse(vals[0][1], o)]
            premieres = {g.cle(vals[0][1]) for _, _, vals in candidats if vals}
            if len(premieres) < 2:
                categories["les candidats donnent la même réponse (ou une seule) : rien à demander"] += 1
            elif not justes:
                categories["réponses différentes, aucune juste"] += 1
            elif justes[0] == candidats[0][0]:
                categories["réponses différentes, le premier de resolve est juste"] += 1
            else:
                categories["réponses différentes, un autre que le premier est juste (la question sauve la réponse)"] += 1
            if justes:
                ctx = {"candidats": candidats, "texte": texte, "relation": rel}
                exemples.append(Exemple(ctx, justes[0], f"2Wiki dev {traj['_id']}, « {texte} »"))
                if len(premieres) >= 2 and len(exemples_q) < 5:
                    exemples_q.append(g.question_de_clarification(candidats, rel))
    m = couverture(g.tuteur_clarification, exemples)
    t = couverture(lambda c: [Option(i, -k, "état") for k, (i, _, _) in enumerate(c["candidats"])], exemples)
    demander = [e for e in exemples if len({g.cle(v[0][1]) for _, _, v in e.contexte["candidats"] if v}) >= 2]
    # la décision du tuteur : demander seulement entre deux articles (graphie avec une majuscule) aux réponses différentes
    poses = []
    for e in exemples:
        ctx = dict(e.contexte)
        g.tuteur_clarification(ctx)
        if ctx["demander"]:
            poses.append(e)
    utiles = sum(1 for e in poses if e.attendu != e.contexte["candidats"][0][0])
    categories["questions posées par le tuteur (deux articles aux réponses différentes)"] = len(poses)
    categories["dont utiles (le premier de resolve est faux, un autre est juste)"] = utiles
    m_dem = couverture(g.tuteur_clarification, demander)
    t_dem = couverture(lambda c: [Option(i, -k, "état") for k, (i, _, _) in enumerate(c["candidats"])], demander)
    concret = next((cas_concret(g.tuteur_clarification, e) for e in poses), None)
    exemples_q = [g.question_de_clarification(e.contexte["candidats"], e.contexte["relation"]) for e in poses[:8]] or exemples_q
    enregistrer(10, "question de clarification (homonymes)", m, t, {
        "jeu": "2Wiki dev : chaque resolve de l'oracle qui rend au moins deux nœuds ; bonne option = le nœud dont follow(relation de la "
               "preuve) rend la valeur de la preuve en tête",
        "témoin": "l'ordre de resolve (le premier pris, sans question)", "catégories": dict(categories),
        "quand les réponses diffèrent (la question est posée)": {"tuteur": m_dem, "témoin": t_dem},
        "questions de clarification écrites": exemples_q}, concret)


# ───────────────────────────────────────────── cas 11 et 13 ─────────────────────────────────────────────


def bilan_decisions(exemples, choisir) -> dict:
    """Refus justifiés / injustifiés et réponses justes / fausses d'une politique (la première option)."""
    b = Counter()
    for e in exemples:
        top = choisir(e)
        if top[0] == "refuser":
            b["refus justifié" if e.attendu[0] == "refuser" else "refus injustifié"] += 1
        else:
            b["réponse juste" if top == e.attendu else "réponse fausse"] += 1
    return dict(b)


def cas_11() -> None:
    T = g.tables()
    exemples = []
    for traj in g.charger_jsonl(ORACLE_DEV):
        for rel, vals, att in g.points_de_decision(traj):
            k = next((v[0] for v in vals if g.meme_reponse(v[1], att)), None)
            attendu = ("répondre", k) if k is not None else ("refuser", rel)
            exemples.append(Exemple({"valeurs": vals, "relation": rel}, attendu, f"2Wiki dev {traj['_id']} ({traj['type']})"))

    def temoin(c):
        vals = c["valeurs"]
        return [Option(("répondre", v[0]), float(v[2]) - k * 1e-3, "état") for k, v in enumerate(vals)] + \
            [Option(("refuser", c["relation"]), -1.0 if vals else 1.0, "état")]

    def strict(c):
        # la politique de l'oracle : refuser sur une égalité en tête ou sans valeur
        vals = c["valeurs"]
        if not vals or (len(vals) > 1 and vals[0][2] == vals[1][2]):
            return [Option(("refuser", c["relation"]), 1.0, "état")] + [Option(("répondre", v[0]), 0.0, "état") for v in vals]
        return temoin(c)

    m = couverture(g.tuteur_refus, exemples)
    t = couverture(temoin, exemples)

    def top(f):
        return lambda e: max(f(e.contexte), key=lambda o: o.score).valeur

    bilans = {"tuteur": bilan_decisions(exemples, top(g.tuteur_refus)), "témoin (répondre dès qu'une valeur existe)":
              bilan_decisions(exemples, top(temoin)), "politique stricte de l'oracle (refus sur égalité)": bilan_decisions(exemples, top(strict))}
    concret = next((cas_concret(g.tuteur_refus, e) for e in exemples if e.contexte["valeurs"] and e.attendu[0] == "refuser"
                    and not g.traits_d_un_resultat(e.contexte["valeurs"], e.contexte["relation"], T["natures"])[3]), None)
    enregistrer(11, "refus justifié", m, t, {
        "jeu": "oracle du dev (modèle d'interaction, base 2wiki-contextes) : le dernier follow des questions compositional et inference ; "
               "attendu = répondre la valeur qui est la bonne réponse, refuser quand elle n'est pas rendue",
        "témoin": "répondre la valeur la plus comptée dès qu'il y en a une", "bilans": bilans}, concret)


def cas_13() -> None:
    exemples, corrections = [], []
    for d in g.charger_jsonl(DIALOGUES_DEV):
        if not d.get("tours"):
            continue
        for rel, vals, att in g.points_de_decision(d):
            issue = g.issue_d_un_resultat(vals, att)
            acte = {"haut": "répondre", "autre": "demander", "absent": "refuser"}[issue]
            exemples.append(Exemple({"valeurs": vals, "relation": rel}, acte, f"dialogue dev, « {d['question']} »"))
            if issue == "autre" and len(vals) >= 2:
                k = next(v[0] for v in vals if g.meme_reponse(v[1], att))
                if k != vals[0][0]:
                    corrections.append(Exemple({"valeurs": vals, "relation": rel, "correction": True, "dite": vals[0][0]}, k,
                                               f"dialogue dev, « {d['question']} »"))

    def temoin(c):
        return [Option("répondre" if c["valeurs"] else "refuser", 1.0, "état")] + \
            [Option(a, 0.0, "état") for a in g.ACTES if a != ("répondre" if c["valeurs"] else "refuser")]

    m = couverture(g.tuteur_acte_dialogue, exemples)
    t = couverture(temoin, exemples)
    mc = couverture(g.tuteur_acte_dialogue, corrections)
    actes = Counter(e.attendu for e in exemples)
    concret = next((cas_concret(g.tuteur_acte_dialogue, e) for e in exemples if e.attendu == "demander"), None)
    concret_c = cas_concret(g.tuteur_acte_dialogue, corrections[0]) if corrections else None
    enregistrer(13, "acte de dialogue suivant", m, t, {
        "jeu": "dialogues du dev (deux tours, modèle d'interaction) ; acte attendu selon la place de la bonne réponse dans le résultat : en "
               "tête seule → répondre, rendue mais pas seule en tête → demander, absente → refuser",
        "témoin": "répondre dès qu'une valeur existe, sinon refuser", "actes attendus": dict(actes),
        "correction (« non, l'autre ») : options = les valeurs écartées": mc, "cas concret de correction": concret_c}, concret)


# ───────────────────────────────────────────── cas 12 ─────────────────────────────────────────────


def cas_12() -> None:
    ctx = {"texte": "actor", "langue": "fr", "formes": {"en": "actor", "fr": "acteur"}}
    concret = cas_concret(g.tuteur_langue, Exemple(ctx, "acteur", "fabriqué : aucune base n'a de formes dans une autre langue"))
    vide = {"exemples": 0, "couverture": {"1": 0.0, "5": 0.0, "20": 0.0}, "présent dans la liste": 0.0,
            "taille_liste": {"médiane": 0, "moyenne": 0, "p95": 0}, "liste_vide": 0.0}
    enregistrer(12, "langue (non mesuré)", vide, vide, {
        "non mesuré": "aucune donnée : les bases takalaya de Cortex sont en anglais seul (symboles d'une seule langue), la base Wikidata "
                      "extraite (wikidata_enwiki.sqlite) n'a que les libellés anglais, 2Wiki et le jeu V2 sont en anglais",
        "donnée qui manque": "les libellés d'une autre langue (rdfs:label@fr) des valeurs de relation et de métier, tirés du dump "
                             "latest-truthy.nt.bz2 (43,6 Go, déjà sur le disque), et des questions écrites dans cette langue"}, concret)


# ───────────────────────────────────────────── cas 20 ─────────────────────────────────────────────


def cas_20() -> None:
    T = g.tables()
    exemples = []
    for p in paires_test():
        faits = [tuple(f) for f in p["faits"]]
        V = g.Valeurs(faits)
        js = g.jetons(p["sortie"])
        et = V.etendues(js)
        ordre = g.ordre_des_faits(faits, et, V.sujet)
        for f, h in zip(ordre, ordre[1:]):
            c = g.connecteur_entre(js, et, f, h)
            if c is not None:
                exemples.append(Exemple({"avant": f, "apres": h}, c, f"interface test, {p['titre']}"))
    m = couverture(g.tuteur_connecteur, exemples)
    tous = Counter()
    for (lien, rel), c in T["connecteurs"].items():
        if rel == "*":
            tous.update(c)
    rang = {x: i + 1 for i, (x, _) in enumerate(tous.most_common())}
    t = couverture_par_rang([rang.get(e.attendu) for e in exemples], len(rang))
    par_lien = Counter(g.lien_entre(e.contexte["avant"], e.contexte["apres"]) for e in exemples)
    concret = next((cas_concret(g.tuteur_connecteur, e) for e in exemples if g.lien_entre(e.contexte["avant"], e.contexte["apres"]) == "chaîne"), None)
    enregistrer(20, "connecteur entre deux faits", m, t, {
        "jeu": "test de l'interface : deux faits dits l'un après l'autre ; connecteur = le mot de liaison écrit entre eux (« ∅ » sans "
               "liaison, même proposition)", "témoin": "les connecteurs par fréquence, tous liens confondus",
        "attendus": dict(Counter(e.attendu for e in exemples).most_common(12)), "liens": dict(par_lien)}, concret)


# ───────────────────────────────────────────── cas 21 ─────────────────────────────────────────────


def cas_21() -> None:
    T = g.tables()
    exemples = []
    for q in json.load(open(DEV_2WIKI, encoding="utf-8")):
        exemples.append(Exemple({"question": q["question"]}, g.sorte_de_reponse(q), f"2Wiki dev {q['_id']} ({q['type']})"))
    m = couverture(g.tuteur_forme_reponse, exemples)
    prior = T["formes_de_question"]["tout"]
    t = couverture(lambda c: [Option(s, k, "comptes") for s, k in prior.items()], exemples)
    concret = cas_concret(g.tuteur_forme_reponse, exemples[0])
    enregistrer(21, "forme de la réponse selon la question", m, t, {
        "jeu": "2Wiki dev, 12 576 questions ; sorte attendue tirée de la réponse et de la dernière preuve", "témoin": "la sorte la plus "
        "fréquente du train, sans lire la question", "sortes attendues": dict(Counter(e.attendu for e in exemples)),
        "forme de phrase de chaque sorte": g.FORME_DE_REPONSE}, concret)


# ───────────────────────────────────────────── cas 22 ─────────────────────────────────────────────


def cas_22() -> None:
    exemples = []
    deux_valeurs = 0
    for traj in g.charger_jsonl(ORACLE_DEV):
        if traj["type"] not in ("comparison", "bridge_comparison") or traj["attendu"].lower() in ("yes", "no"):
            continue
        noms = traj.get("entites") or []
        if len(noms) < 2:
            continue
        faits = [tuple(f) for f in traj.get("faits", [])]
        dates = [f for f in faits if g.est_date_iso(f[2])]
        deux_valeurs += len(dates) >= 2
        exemples.append(Exemple({"question": traj["question"], "noms": noms, "faits": faits}, traj["attendu"],
                                f"2Wiki dev {traj['_id']} ({traj['type']})"))

    def egal(a, b):
        return g.cle(a) == g.cle(b)

    m = couverture(g.tuteur_comparaison_fermee, exemples, egal=egal)
    t = couverture(lambda c: [Option(n, -k, "état") for k, n in enumerate(c["noms"])], exemples, egal=egal)
    concret = cas_concret(g.tuteur_comparaison_fermee, exemples[0])
    decides = sum(1 for e in exemples if max(o.score for o in g.tuteur_comparaison_fermee(e.contexte)) == 1.0)
    enregistrer(22, "comparaison fermée", m, t, {
        "jeu": "oracle du dev : questions comparison et bridge_comparison dont la réponse est un nom (pas oui / non) ; noms = ceux que "
               "l'oracle lit dans la question ; faits = ceux que takalaya rend", "témoin": "le premier nom de la question",
        "questions où les faits décident": decides, "questions où deux dates sont dans les faits (la phrase peut dire les deux)":
        deux_valeurs}, concret)


# ───────────────────────────────────────────── cas 25 ─────────────────────────────────────────────

SORTES_D_OEUVRE = ("film", "song", "album", "book", "novel")


def cas_25() -> None:
    reels, fabriques = [], []
    for d in g.charger_jsonl(DIALOGUES_DEV):
        if not d.get("tours") or len(d.get("appels", [])) < 3:
            continue
        (r_q, r_r), (f1_q, f1_r), (f2_q, _) = d["appels"][:3]
        if not r_q.startswith("resolve") or not f1_q.startswith("follow") or not f2_q.startswith("follow"):
            continue
        sujet = g.lire_resultat(r_r)
        vals = g.lire_resultat(f1_r)
        if not sujet or not vals:
            continue
        m = re.search(r"\b(" + "|".join(SORTES_D_OEUVRE) + r")\b", d["question"])
        sorte = m.group(1) if m else None
        e1 = {"id": sujet[0][0], "relation": None, "nature": "work" if sorte else None, "sorte": sorte}
        e2 = {"id": vals[0][0], "relation": d["relations"][0], "nature": vals[0][3], "sorte": None}
        cible = int(re.search(r"#(\d+)", f2_q).group(1))
        q2 = d["tours"][1]["question"]
        reels.append(Exemple({"question": q2, "entites": [e1, e2]}, cible, f"dialogue dev, « {d['question']} »"))
        if sorte:
            fabriques.append(Exemple({"question": f"And when was the {sorte} released?", "entites": [e1, e2]}, e1["id"],
                                     f"fabriqué depuis le dialogue « {d['question']} »"))

    def recence(c):
        return [Option(e["id"], k, "état") for k, e in enumerate(c["entites"])]

    m = couverture(g.tuteur_ellipse, reels)
    t = couverture(recence, reels)
    mf = couverture(g.tuteur_ellipse, fabriques)
    tf = couverture(recence, fabriques)
    concret = cas_concret(g.tuteur_ellipse, reels[0]) if reels else None
    concret_f = cas_concret(g.tuteur_ellipse, fabriques[0]) if fabriques else None
    enregistrer(25, "ellipse d'un tour au suivant", m, t, {
        "jeu": "dialogues du dev : le second tour (« And who is the mother of the director? ») ; attendu = le nœud que le dialogue suit "
               "au second tour", "témoin": "la récence (la dernière entité dite)",
        "jeu fabriqué (le second tour renvoie au sujet du premier : « And when was the film released? »)": {"tuteur": mf, "témoin": tf},
        "cas concret fabriqué": concret_f}, concret)


# ───────────────────────────────────────────── cas 26 ─────────────────────────────────────────────


def cas_26() -> None:
    exemples = []
    non_retrouvees, total = Counter(), Counter()
    for p in paires_test():
        faits = [tuple(f) for f in p["faits"]]
        V = g.Valeurs(faits)
        js = g.jetons(p["sortie"])
        vues = set()
        for a, z, c, v, sorte in V.etendues(js):
            if v in vues:
                continue
            vues.add(v)
            classe = g._classe_de_forme(c, v)
            # l'écriture d'origine (avec ses espaces) de l'étendue
            ecrit = " ".join(js[a:z])
            exemples.append(Exemple({"valeur": v, "classe": classe}, ecrit, f"interface test, {p['titre']}"))
        for v in V.classe:
            k = g._classe_de_forme(V.classe[v], v)
            total[k] += 1
            if v not in vues:
                non_retrouvees[k] += 1

    def egal(a, b):
        return g.cle(a) == g.cle(b)

    m = couverture(g.tuteur_nom_propre, exemples, egal=egal)
    t = couverture(lambda c: [Option(g.formes_de_valeur(c["valeur"])[0][0], 1.0, "état")] if g.formes_de_valeur(c["valeur"]) else [],
                   exemples, egal=egal)
    par_classe = {}
    for k in ("sujet", "objet", "date", "tiers"):
        sous = [e for e in exemples if e.contexte["classe"] == k]
        if sous:
            par_classe[k] = couverture(g.tuteur_nom_propre, sous, egal=egal)["couverture"]
    # les noms déformés par le modèle (première phrase du faisceau) : inventions de nom
    deformes = Counter()
    for x in g.charger_jsonl(SORTIES_MODELE):
        for s in x["inventions_premiere"]:
            c = categorie_d_invention(s)
            if c in ("nom coupé", "nom composé", "nom ou nombre hors de l'entrée"):
                deformes[c] += 1
    concret = next((cas_concret(g.tuteur_nom_propre, e) for e in exemples if e.contexte["classe"] == "sujet"
                    and g.cle(e.attendu) != g.cle(e.contexte["valeur"]) and len(e.contexte["valeur"].split()) >= 3), None)
    # des valeurs non retrouvées, pour les lire
    lus = []
    for p in paires_test():
        faits = [tuple(f) for f in p["faits"]]
        V = g.Valeurs(faits)
        vues = {v for _, _, _, v, _ in V.etendues(g.jetons(p["sortie"]))}
        for s_, r, o in faits:
            if o not in vues and V.classe.get(o, "").startswith("<O") and len(lus) < 40 and hash(p["titre"]) % 7 == 0:
                lus.append({"phrase": p["sortie"], "fait": [s_, r, o]})
    enregistrer(26, "titres et noms propres copiés tels quels", m, t, {
        "jeu": "test de l'interface : chaque valeur des faits écrite dans la référence (première écriture) ; attendu = la forme écrite",
        "témoin": "la copie exacte seule (option unique)", "par classe de valeur (couverture)": par_classe,
        "valeurs des faits non retrouvées dans la référence (omises, ou écrites hors des formes permises)":
            {k: [non_retrouvees[k], total[k]] for k in total},
        "inventions de nom dans la première phrase du faisceau": dict(deformes), "objets non retrouvés, à lire": lus}, concret)


FACTEURS = (1.0, 0.3, 0.1, 0.03, 0.01, 0.0)


def cas_108() -> None:
    """La cohérence du cas 8 en pénalité (décision de l'utilisateur, 2 novembre 2026) : pour chaque facteur, la couverture du mot suivant
    sur les références du test, et le rang du premier mot non relié des inventions que le filtre dur excluait."""
    # les pas des références
    pas = []
    for p in paires_test():
        faits = [tuple(f) for f in p["faits"]]
        V = g.Valeurs(faits)
        admis = g._mots_admis({r for _, r, _ in faits}, None)
        js = g.jetons(p["sortie"])
        for i in range(len(js) + 1):
            att = js[i].lower() if i < len(js) else g.FIN
            pas.append(Exemple({"faits": faits, "prefixe": js[:i], "valeurs": V, "admis": admis}, att, f"interface test, {p['titre']}"))
    # les inventions que le filtre dur excluait : le premier jeton hors de la liste cohérente (et dans la liste simple)
    inventions = []
    for x in g.charger_jsonl(SORTIES_MODELE):
        if not x["inventions_premiere"]:
            continue
        e = g.lire_entree(x["entree"])
        V = g.Valeurs(e["faits"])
        admis = g._mots_admis({r for _, r, _ in e["faits"]}, None)
        js = g.jetons(x["premiere"])
        for i in range(len(js)):
            if js[i].lower() not in permises(V, admis, js[:i], True):
                inventions.append((Exemple({"faits": e["faits"], "prefixe": js[:i], "valeurs": V, "admis": admis}, js[i].lower(),
                                           x["premiere"]), js[i].lower() in permises(V, admis, js[:i])))
                break
    tableau = {}
    for f in FACTEURS:
        m = couverture(lambda c: g.tuteur_mot_suivant({**c, "pénalité_cohérence": f}), pas)
        rangs = Counter()
        for ex, dans_la_liste in inventions:
            if not dans_la_liste:
                rangs["hors de la liste simple (nom abîmé)"] += 1
                continue
            opts = sorted(g.tuteur_mot_suivant({**ex.contexte, "pénalité_cohérence": f}), key=lambda o: -o.score)
            r = next(k + 1 for k, o in enumerate(opts) if o.valeur == ex.attendu)
            rangs["rang 1"] += r == 1
            rangs["rang 2 à 5"] += 1 < r <= 5
            rangs["rang 6 à 20"] += 5 < r <= 20
            rangs["au-delà du rang 20"] += r > 20
        tableau[str(f)] = {"couverture": m["couverture"], "présent": m["présent dans la liste"], "inventions": dict(rangs)}
        c = m["couverture"]
        print(f"facteur {f} : {c['1']:.4f}/{c['5']:.4f}/{c['20']:.4f} ; inventions {dict(rangs)}", flush=True)
    # le cas concret : Tebrau River / Johor
    concret = None
    for ex, dans in inventions:
        if ex.attendu == "johor":
            concret = {str(f): cas_concret(lambda c: g.tuteur_mot_suivant({**c, "pénalité_cohérence": f}), ex, 6) for f in (1.0, g.PENALITE_COHERENCE)}
            concret["phrase"] = ex.provenance
            break
    defaut = str(g.PENALITE_COHERENCE)
    ecrire_mesure("texte", 108, "mot suivant, cohérence en pénalité", couverture(g.tuteur_mot_suivant, pas),
                  {"facteur par défaut": g.PENALITE_COHERENCE, "par facteur": tableau, "inventions retenues": len(inventions),
                   "jeu": "test de l'interface (références, 74 802 pas) ; inventions : premières phrases du faisceau que le filtre dur "
                          "excluait, rang du premier mot non relié", "partage": PARTAGE})
    RESULTATS["108"] = {"nom": "mot suivant, cohérence en pénalité", "par facteur": tableau, "défaut": defaut, "cas concret": concret}


CAS = {108: cas_108, 6: cas_6, 7: cas_7, 8: cas_8, 9: cas_9, 10: cas_10, 11: cas_11, 12: cas_12, 13: cas_13, 20: cas_20, 21: cas_21, 22: cas_22,
       25: cas_25, 26: cas_26}


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Le banc du groupe G6.")
    p.add_argument("--cas", type=int, nargs="*", default=sorted(n for n in CAS if n != 108))
    a = p.parse_args(argv)
    if SORTIE_CAS.exists():
        RESULTATS.update(json.load(open(SORTIE_CAS, encoding="utf-8")))
    for n in a.cas:
        t0 = time.time()
        CAS[n]()
        print(f"  ({time.time() - t0:.0f} s)", flush=True)
        SORTIE_CAS.write_text(json.dumps(_jsonable(RESULTATS), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
