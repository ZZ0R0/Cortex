"""Le banc de G1 b (la suite de G1) : comptes refaits au train avec le fait de C1, exemples de G1 enrichis, mesure avant / après.

À quoi ça sert : juger, sur les MÊMES exemples tenus à part que G1 (`data/tuteurs/g1_code_regles/exemples-ast.pkl`), ce que les types
de C1 et les successions de C0 changent aux tuteurs 23, 27, 31, 34, 38 (et mesurer les cas 18 et 8 prolongés).

Le partage est celui de G1 (aucune fuite) : comptes sur le côté `train` des bases `code-*.rkyv` (CommitPackFT train par dépôt, stdlib et
tiers hors dev / test de P3) ; mesures sur CommitPackFT test (`cpft-test`, principal), CommitPackFT dev (`cpft-dev`, réglage), P3 test
(`p3-test`), Cortex (`cortex`). Les exemples sont REFAITS depuis les mêmes fichiers par des boucles identiques à celles de G1, puis
alignés sur ceux de G1 (même contexte de G1, même attendu, même fichier) ; un écart est compté et dit.

L'index de C1 (`typage.construire_index` : typeshed stdlib + tiers, paquets tiers relus dans les bases) est construit une fois par
commande (70 s, 2 Go) ; chaque fichier tenu à part de CommitPackFT ou de Cortex est typé dans l'index de son projet (les autres fichiers
du même dépôt présents dans la base, le fichier lui-même lu en premier).

Exemple : `cd poc && ./lancer.sh ../.venv/bin/python -m tuteurs.g1b_code_regles_suite_banc comptes --ouvriers 2`, puis `exemples`,
puis `mesurer` → `data/mesures/tuteurs/code-123.json`, `code-131.json`, `code-134.json`, `code-138.json`.
"""

from __future__ import annotations

import argparse
import ast
import json
import pickle
import random
import sys
import time
import warnings
from collections import Counter, defaultdict
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parent.parent
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from connaissance import typage as ty  # noqa: E402
from tuteurs import Exemple, couverture, ecrire_mesure  # noqa: E402
from tuteurs import g1_code_regles as g  # noqa: E402
from tuteurs import g1_code_regles_banc as gb  # noqa: E402
from tuteurs import g1b_code_regles_suite as s  # noqa: E402

warnings.filterwarnings("ignore", category=SyntaxWarning)
DONNEES = RACINE_POC / "data" / "tuteurs" / "g1b_code_regles_suite"
GRAINE = 20261103
CAS_TYPES = ("23", "31", "31-mutations", "34", "38")
INDEX: ty.Index | None = None


def journal(texte: str) -> None:
    print(time.strftime("%H:%M:%S"), texte, flush=True)


def construire_index() -> ty.Index:
    global INDEX
    if INDEX is None:
        INDEX = ty.construire_index(journal)
    return INDEX


# ═══════════════════════════════ les fichiers, rangés par projet ═══════════════════════════════

def entrees_de_la_base(base: str) -> list[dict]:
    return json.loads((gb.BASES / f"code-{base}.index" / "fichiers.json").read_text(encoding="utf-8"))


def groupes_par_projet(fichiers: list[tuple[str, int, str, str]]) -> list[tuple[str, str | None, list]]:
    """[(base, projet ou rien, [(base, calque, chemin, côté)])] : CommitPackFT et Cortex par projet (un index de projet) ; la
    bibliothèque et les paquets tiers sans projet (leurs modules sont déjà dans l'index de C1), par paquets de 100 fichiers."""
    projet_de = {}
    for base in ("commitpackft", "cortex"):
        for e in entrees_de_la_base(base):
            projet_de[(base, e["calque"])] = e["projet"]
    par: dict[tuple, list] = defaultdict(list)
    sans: dict[str, list] = defaultdict(list)
    for f in fichiers:
        p = projet_de.get((f[0], f[1]))
        if p is None:
            sans[f[0]].append(f)
        else:
            par[(f[0], p)].append(f)
    sortie = [(b, p, v) for (b, p), v in par.items()]
    for b, v in sans.items():
        sortie += [(b, None, v[i:i + 100]) for i in range(0, len(v), 100)]
    return sortie


_ENTREES: dict[str, dict] = {}


def fichiers_du_projet(base: str, projet: str) -> list[dict]:
    if base not in _ENTREES:
        d = defaultdict(list)
        for e in entrees_de_la_base(base):
            d[e["projet"]].append(e)
        _ENTREES[base] = d
    return _ENTREES[base][projet]


def typages_du_groupe(index: ty.Index, base: str, projet: str | None, fichiers: list):
    """Pour chaque fichier du groupe : (fichier, `g.Fichier`, `s.Typage`) ; l'index du projet est construit une fois, ou par fichier
    quand le projet contient deux textes du même module (deux versions d'un même fichier)."""
    entrees = fichiers_du_projet(base, projet) if projet is not None else []
    textes = []
    for e in entrees:
        t = gb.texte_du_fichier(base, e["calque"]) or ""
        textes.append((ty.module_du_fichier(base, e["chemin"]), t, e["chemin"].endswith("__init__.py")))
    doublons = len({m for m, _, _ in textes}) < len(textes)
    commun = None
    if projet is not None and not doublons:
        commun = s.projet_type(index, textes)
    for f in fichiers:
        b, calque, chemin, cote = f
        texte = gb.texte_du_fichier(b, calque)
        if not texte:
            continue
        try:
            F = g.Fichier(texte, chemin)
        except (SyntaxError, ValueError, RecursionError, MemoryError):
            yield f, None, None
            continue
        module = ty.module_du_fichier(b, chemin)
        if projet is None:
            ix, arbres = index, {}
        elif commun is not None:
            ix, arbres = commun
        else:
            autres = [(m, t, p) for m, t, p in textes if m != module] + [(module, texte, chemin.endswith("__init__.py"))]
            ix, arbres = s.projet_type(index, autres, module)
        yield f, F, s.Typage(ix, F, module, dict(arbres))


# ═══════════════════════════════ les comptes refaits au train (23t, 38t) ═══════════════════════════════

def _ouvrier_init() -> None:
    g.utiliser(bibliotheque=g.Bibliotheque())


def _compter_groupe(groupe) -> dict:
    base, projet, fichiers = groupe
    C = g.Comptes()
    for f, F, T in typages_du_groupe(INDEX, base, projet, fichiers):
        if F is None:
            C.divers["fichiers illisibles"] += 1
            continue
        try:
            s.compter_types(F, T, C)
        except RecursionError:
            C.divers["fichiers trop profonds"] += 1
    return C.etat()


def commande_comptes(ouvriers: int, limite: int | None) -> None:
    import multiprocessing as mp
    DONNEES.mkdir(parents=True, exist_ok=True)
    construire_index()
    fichiers = gb.fichiers_du_cote({"train"})
    if limite:
        random.Random(GRAINE).shuffle(fichiers)
        fichiers = fichiers[:limite]
    groupes = groupes_par_projet(fichiers)
    random.Random(GRAINE).shuffle(groupes)
    journal(f"train : {len(fichiers)} fichiers, {len(groupes)} groupes")
    C = g.Comptes()
    t0 = time.time()
    with mp.get_context("fork").Pool(ouvriers, initializer=_ouvrier_init, maxtasksperchild=200) as pool:
        for i, etat in enumerate(pool.imap_unordered(_compter_groupe, groupes, chunksize=4)):
            C.fusionner(g.Comptes.depuis(etat))
            if i % 500 == 0:
                journal(f"groupes {i + 1} / {len(groupes)} ({time.time() - t0:.0f} s) ; {C.divers['fichiers']} fichiers")
    journal(f"comptés : {dict(C.divers)}")
    with open(DONNEES / "comptes-types.pkl", "wb") as f:
        pickle.dump(C.etat(), f)
    journal(f"écrit {DONNEES / 'comptes-types.pkl'}")


# ═══════════════════════════════ les exemples de G1, enrichis ═══════════════════════════════

def projection(cas: str, ctx: dict, att) -> tuple:
    """Ce qui identifie un exemple de G1 (son contexte tel que G1 l'avait, et l'attendu)."""
    if cas == "23":
        c = s.contexte_g1_23(ctx) if "rend_none_g1" in ctx else ctx
        return (c["producteur"], c["dernier"], c["rend_none"], att)
    if cas == "38":
        c = s.contexte_g1_38(ctx) if "coroutine_g1" in ctx else ctx
        return (c["appelé"], c["dernier"], c["coroutine"], c["source"], c["place"], att)
    if cas in ("31", "31-mutations"):
        return (ctx["méthode"], ctx["place"], ctx["cible_est_x"], ctx.get("mutation"), att)
    if cas == "34":
        c = ctx["classe"]
        return (ctx["courant"], att, c["init"], c["ailleurs"], c["méthodes"], c["hérités"], c["bases_inconnues"])
    raise ValueError(cas)


def commande_exemples() -> None:
    """Refait les événements des cas 23, 31, 34, 38 des fichiers tenus à part avec le fait de C1, puis les aligne sur les exemples de G1."""
    DONNEES.mkdir(parents=True, exist_ok=True)
    C, paires = gb.charger_comptes()
    g.utiliser(C, g.Bibliotheque(), paires)
    index = construire_index()
    with open(gb.DONNEES / "exemples-ast.pkl", "rb") as f:
        G1 = pickle.load(f)["tenus"]
    fichiers = gb.fichiers_du_cote(set(gb.TENUS_A_PART))
    ordre = {f[:2]: i for i, f in enumerate(fichiers)}
    groupes = groupes_par_projet(fichiers)
    par_fichier: dict[tuple, dict] = {}
    t0 = time.time()
    n = 0
    for groupe in groupes:
        for f, F, T in typages_du_groupe(index, *groupe):
            if F is None:
                continue
            try:
                par_fichier[f[:2]] = {"23": s.evenements_23_types(F, T), "31": s.evenements_31_types(F, T),
                                      "31-mutations": s.mutations_31_types(F, T), "34": s.evenements_34_types(F, T),
                                      "38": s.evenements_38_types(F, T), "côté": f[3], "chemin": f[2]}
            except RecursionError:
                continue
            n += 1
            if n % 500 == 0:
                journal(f"{n} / {len(fichiers)} fichiers ({time.time() - t0:.0f} s)")
    # dans l'ordre des fichiers de G1, les listes complètes par côté et par cas
    complets: dict[str, dict[str, list]] = defaultdict(lambda: defaultdict(list))
    for cle in sorted(par_fichier, key=lambda k: ordre[k]):
        d = par_fichier[cle]
        for cas in CAS_TYPES:
            complets[d["côté"]][cas] += [(c, a, d["chemin"]) for c, a in d[cas]]
    sortie, bilan = {}, {}
    for cote, par_cas in G1.items():
        sortie[cote] = {}
        for cas in CAS_TYPES:
            ref = par_cas.get(cas, [])
            mien = complets.get(cote, {}).get(cas, [])
            if len(ref) == len(mien) and all(projection(cas, a[0], a[1]) == projection(cas, b[0], b[1]) and a[2] == b[2]
                                             for a, b in zip(ref, mien)):
                sortie[cote][cas] = mien
                bilan[f"{cote} {cas}"] = {"G1": len(ref), "refaits": len(mien), "alignés": len(mien), "mode": "même suite"}
                continue
            # G1 a tiré N_MAX exemples au hasard (ou un fichier diffère) : appariement par (fichier, contexte de G1, attendu)
            reserve: dict[tuple, list] = defaultdict(list)
            for x in mien:
                reserve[(x[2], projection(cas, x[0], x[1]))].append(x)
            aligne, manquants = [], 0
            for c, a, chemin in ref:
                lst = reserve.get((chemin, projection(cas, c, a)))
                if lst:
                    aligne.append(lst.pop(0))
                else:
                    manquants += 1
            sortie[cote][cas] = aligne
            bilan[f"{cote} {cas}"] = {"G1": len(ref), "refaits": len(mien), "alignés": len(aligne), "manquants": manquants,
                                      "mode": "appariement"}
    journal(f"alignement : {json.dumps(bilan, ensure_ascii=False)}")
    with open(DONNEES / "exemples-types.pkl", "wb") as f:
        pickle.dump({"tenus": sortie, "bilan": bilan}, f)
    journal(f"écrit exemples-types.pkl ({time.time() - t0:.0f} s)")


# ═══════════════════════════════ la mesure avant / après ═══════════════════════════════

def _ex(liste: list, filtre=None, contexte=None) -> list[Exemple]:
    return [Exemple(contexte(c) if contexte else c, a, p) for c, a, p in liste if filtre is None or filtre(c, a)]


def avant_apres(nom: str, avant, apres, temoin, par_cote: dict[str, list[Exemple]], vers_g1=None) -> dict:
    """La couverture de G1 (avant), de la variante branchée (après) et du témoin naïf, sur chaque côté ; `vers_g1` rend le contexte
    tel que G1 l'avait."""
    sortie = {"avant (G1)": {}, "après": {}, "témoin": {}}
    for cote, ex in par_cote.items():
        if not ex:
            continue
        ex_g1 = [Exemple(vers_g1(e.contexte), e.attendu, e.provenance) for e in ex] if vers_g1 else ex
        sortie["avant (G1)"][cote] = couverture(avant, ex_g1)
        t0 = time.time()
        sortie["après"][cote] = couverture(apres, ex)
        sortie["après"][cote]["ms_par_appel"] = round(1000 * (time.time() - t0) / len(ex), 3)
        sortie["témoin"][cote] = couverture(temoin, ex_g1)
    resume = {k: {c: [round(100 * v["couverture"][x], 1) for x in ("1", "5", "20")] for c, v in d.items()} for k, d in sortie.items()}
    journal(f"{nom} : {json.dumps(resume, ensure_ascii=False)}")
    return sortie


def _court(o) -> dict:
    v = o.valeur
    return {"valeur": v if isinstance(v, (str, int, float, bool)) or v is None else repr(v), "score": round(float(o.score), 4),
            "source": o.source}


def cas_concret(avant, apres, exemples: list[Exemple], rng, filtre=None, vers_g1=None, decrire=None) -> dict | None:
    """Un exemple tiré au hasard (graine fixe) parmi ceux que `filtre` garde : son contexte, les 5 premières options avant et après."""
    cands = [e for e in exemples if filtre is None or filtre(e)]
    if not cands:
        return None
    e = rng.choice(cands)
    av = sorted(avant(vers_g1(e.contexte) if vers_g1 else e.contexte), key=lambda o: -o.score)
    ap = sorted(apres(e.contexte), key=lambda o: -o.score)
    return {"provenance": e.provenance, "contexte": decrire(e.contexte) if decrire else e.contexte,
            "attendu": e.attendu, "avant (5 premières)": [_court(o) for o in av[:5]], "taille avant": len(av),
            "après (5 premières)": [_court(o) for o in ap[:5]], "taille après": len(ap)}


def ecrire_avant_apres(numero: int, nom: str, r: dict, details: dict, principal: str = "cpft-test") -> None:
    mesure = r["après"].get(principal) or next(iter(r["après"].values()))
    ecrire_mesure("code", numero, nom, mesure, {
        "jeu principal": principal, "variante de": f"code-{numero - 100}.json (G1) ; mêmes exemples tenus à part que G1",
        "partage": "comptes : côté train des bases code-*.rkyv (comme G1) ; tenus à part : CommitPackFT dev / test, P3 test, Cortex",
        "avant / après / témoin, tous les côtés": r, **details})


def charger_tout() -> tuple:
    C, paires = gb.charger_comptes()
    with open(DONNEES / "comptes-types.pkl", "rb") as f:
        Ct = g.Comptes.depuis(pickle.load(f))
    for cas in ("23t", "38t"):
        C.t[cas] = Ct.t[cas]
    C.divers.update({"types " + k: v for k, v in Ct.divers.items()})
    g.utiliser(C, None, paires)
    with open(DONNEES / "exemples-types.pkl", "rb") as f:
        E = pickle.load(f)
    return C, E


def commande_mesurer(cas_voulus: set[str] | None) -> None:
    C, E = charger_tout()
    tenus = E["tenus"]
    rng = random.Random(GRAINE)

    def voulu(c: str) -> bool:
        return cas_voulus is None or c in cas_voulus

    def cotes(cas: str, filtre=None) -> dict[str, list[Exemple]]:
        return {c: _ex(tenus[c][cas], filtre) for c in gb.TENUS_A_PART if tenus.get(c, {}).get(cas)}

    def repartition(cas: str, cle: str) -> dict:
        return {c: dict(Counter(str(x[0][cle]) for x in tenus[c][cas]).most_common()) for c in gb.TENUS_A_PART if tenus.get(c, {}).get(cas)}

    alignement = {k: v for k, v in E["bilan"].items()}

    if voulu("23"):
        par = cotes("23")
        r = avant_apres("123 garde", g.tuteur_garde, s.tuteur_garde_types, g.temoin_garde, par, s.contexte_g1_23)
        sous = {
            "C1 connaît la signature (c1 non vide)": cotes("23", lambda c, a: c["c1"] is not None),
            "C1 dit « peut rendre None »": cotes("23", lambda c, a: c["c1"] in ("possible", "toujours")),
            "le fait a changé (G1 ≠ combiné)": cotes("23", lambda c, a: c["rend_none_g1"] != c["rend_none"]),
            "premier usage = garde ou condition": cotes("23", lambda c, a: a != "usage direct"),
            "producteurs re.match / re.search / re.fullmatch": cotes("23", lambda c, a: c["producteur"] in
                                                                     ("re.match", "re.search", "re.fullmatch")),
        }
        rs = {k: avant_apres("123 " + k, g.tuteur_garde, s.tuteur_garde_types, g.temoin_garde, v, s.contexte_g1_23)
              for k, v in sous.items()}
        concret = cas_concret(g.tuteur_garde, s.tuteur_garde_types, par.get("cpft-test", []), rng,
                              filtre=lambda e: e.contexte["rend_none_g1"] != e.contexte["rend_none"] and e.attendu != "usage direct",
                              vers_g1=s.contexte_g1_23)
        ecrire_avant_apres(123, "la garde avant usage, avec les types de C1", r, {
            "sous-ensembles": rs, "fait de C1 (nature de None dans la signature), par côté": repartition("23", "c1"),
            "fait combiné, par côté": repartition("23", "rend_none"), "fait de G1, par côté": repartition("23", "rend_none_g1"),
            "d'où C1 tient le fait (cpft-test)": dict(Counter(x[0]["c1_source"] for x in tenus["cpft-test"]["23"]).most_common(15)),
            "comptes du train (faits)": {k: v for k, v in C.divers.items() if k.startswith("types 23")},
            "alignement sur G1": {k: v for k, v in alignement.items() if k.endswith(" 23")}, "cas concret": concret})

    if voulu("31"):
        mut = cotes("31-mutations")
        r = avant_apres("131 muter ou rendre (réparation)", g.tuteur_muter_ou_rendre, s.tuteur_muter_ou_rendre_types,
                        g.temoin_muter_ou_rendre, mut)
        reel = avant_apres("131 code réel (1 − fausses alertes)", g.tuteur_muter_ou_rendre, s.tuteur_muter_ou_rendre_types,
                           g.temoin_muter_ou_rendre, cotes("31"))
        par_mut = {m: avant_apres(f"131 {m}", g.tuteur_muter_ou_rendre, s.tuteur_muter_ou_rendre_types, g.temoin_muter_ou_rendre,
                                  cotes("31-mutations", lambda c, a, m=m: c["mutation"] == m))
                   for m in ("sorted→sort", "x = x.m()→x.m()", "x.m()→x = x.m()")}
        connu = avant_apres("131 réparation, méthode connue de C1", g.tuteur_muter_ou_rendre, s.tuteur_muter_ou_rendre_types,
                            g.temoin_muter_ou_rendre, cotes("31-mutations", lambda c, a: c["fait_type"] is not None))
        alertes = Counter(f"{e.contexte['méthode']} ({e.contexte['place']}, {e.contexte['fait_type']})" for e in cotes("31").get("cpft-test", [])
                          if max(s.tuteur_muter_ou_rendre_types(e.contexte), key=lambda o: o.score).valeur != "tel quel")
        concret = cas_concret(g.tuteur_muter_ou_rendre, s.tuteur_muter_ou_rendre_types, mut.get("cpft-test", []), rng,
                              filtre=lambda e: e.contexte["fait_type"] is not None and e.contexte["mutation"] == "x.m()→x = x.m()")
        ecrire_avant_apres(131, "muter ou rendre, avec les types de C1 (réparation des erreurs fabriquées)", r, {
            "code réel (attendu « tel quel »)": reel, "par mutation": par_mut, "méthode connue de C1": connu,
            "fait de C1 (mutations), par côté": repartition("31-mutations", "fait_type"),
            "fait de C1 (code réel), par côté": repartition("31", "fait_type"),
            "fausses alertes de cpft-test après, par méthode (15 premières)": dict(alertes.most_common(15)),
            "alignement sur G1": {k: v for k, v in alignement.items() if " 31" in k}, "cas concret": concret})

    if voulu("34"):
        par = cotes("34")
        r = avant_apres("134 attributs de self", g.tuteur_attributs_self, s.tuteur_attributs_self_types, g.temoin_attributs_self, par)
        ajoute = cotes("34", lambda c, a: bool(c["classe"].get("hérités_c1", frozenset()) - c["classe"]["hérités"]))
        r_aj = avant_apres("134 (C1 ajoute des noms)", g.tuteur_attributs_self, s.tuteur_attributs_self_types, g.temoin_attributs_self,
                           ajoute)
        absents_g1 = cotes("34", lambda c, a: a not in (c["classe"]["init"] | c["classe"]["ailleurs"] | c["classe"]["méthodes"]
                                                         | c["classe"]["hérités"]))
        r_abs = avant_apres("134 (attendu absent des noms de G1)", g.tuteur_attributs_self, s.tuteur_attributs_self_types,
                            g.temoin_attributs_self, absents_g1)
        concret = cas_concret(g.tuteur_attributs_self, s.tuteur_attributs_self_types, absents_g1.get("cpft-test", []), rng,
                              filtre=lambda e: e.attendu in e.contexte["classe"].get("hérités_c1", ()),
                              decrire=lambda c: {"posés dans __init__": sorted(c["classe"]["init"])[:8],
                                                 "hérités de G1 (nombre)": len(c["classe"]["hérités"]),
                                                 "membres de C1 (nombre)": len(c["classe"].get("hérités_c1", ())),
                                                 "membres de C1 absents de G1 (10)": sorted(c["classe"].get("hérités_c1", frozenset())
                                                                                           - c["classe"]["hérités"])[:10]})
        ecrire_avant_apres(134, "les attributs de self, avec les membres de C1", r, {
            "C1 ajoute des noms à la classe": r_aj, "attendu absent des noms de G1": r_abs, "cas concret": concret,
            "alignement sur G1": {k: v for k, v in alignement.items() if k.endswith(" 34")}})

    if voulu("38"):
        par = cotes("38")
        r = avant_apres("138 await", g.tuteur_await, s.tuteur_await_types, g.temoin_await, par, s.contexte_g1_38)
        r_c = avant_apres("138 (C1 connaît l'appelé)", g.tuteur_await, s.tuteur_await_types, g.temoin_await,
                          cotes("38", lambda c, a: c["c1"] is not None), s.contexte_g1_38)
        r_a = avant_apres("138 (appels attendus)", g.tuteur_await, s.tuteur_await_types, g.temoin_await,
                          cotes("38", lambda c, a: a == "await"), s.contexte_g1_38)
        concret = cas_concret(g.tuteur_await, s.tuteur_await_types, par.get("cpft-test", []), rng,
                              filtre=lambda e: e.attendu == "await" and e.contexte["c1"] is not None, vers_g1=s.contexte_g1_38)
        ecrire_avant_apres(138, "await et les coroutines, avec les types de C1", r, {
            "C1 connaît l'appelé": r_c, "appels attendus": r_a, "fait de C1, par côté": repartition("38", "c1"),
            "fait de G1, par côté": repartition("38", "coroutine_g1"),
            "comptes du train (faits)": {k: v for k, v in C.divers.items() if k.startswith("types 38")},
            "alignement sur G1": {k: v for k, v in alignement.items() if k.endswith(" 38")}, "cas concret": concret})


# ═══════════════════════════════ cas 27 avec C0 : les variables fraîches et la place ═══════════════════════════════

def commande_portee() -> None:
    """Pour chaque lecture tenue à part du cas 27 de G1 (`takalaya.pkl`, mêmes 5 000 par côté), la place de la lecture (`⟨si.condition⟩`,
    `⟨appel.argument⟩`, `⟨attribut.objet⟩`) et les variables FRAÎCHES visibles : liées dans la même portée par `v = appel(…)`, avant la
    lecture, et jamais lues depuis ; chacune avec son producteur écrit comme C0 l'écrit (`Extracteur.ecrit`). Lu dans les arbres de
    takalaya (`ArbreDeBase`, une base à la fois), avec les tableaux de C0 (`successions.Extracteur` : portée, cible et valeur d'une
    affectation, appelé d'un appel)."""
    import numpy as np
    from connaissance.arbres import ArbreDeBase
    from connaissance.successions import Extracteur
    with open(gb.DONNEES / "takalaya.pkl", "rb") as f:
        T = pickle.load(f)
    tenus = T["tenus27"]
    par_base: dict[str, list] = defaultdict(list)
    for cote, liste in tenus.items():
        for k, (ctx, att, prov) in enumerate(liste):
            base, _, reste = prov.partition(" fichier #")
            fichier, _, octet = reste.partition(" octet ")
            par_base[base].append((cote, k, int(fichier), int(octet)))
    sortie = {c: [None] * len(v) for c, v in tenus.items()}
    bilan = Counter()
    for base, demandes in par_base.items():
        t0 = time.time()
        A = ArbreDeBase(base)
        X = Extracteur(A)
        lecture = X.lecture
        t_nom, t_attr, r_objet = A.i_type("nom"), A.i_type("attribut"), A.i_role("objet")
        nom = A.attr["attribut:nom"]
        occ = np.flatnonzero((A.type == t_nom) & (A.attr["attribut:contexte"] == lecture))
        o_cle = (A.fichier[occ].astype(np.uint64) << np.uint64(32)) | A.debut[occ].astype(np.uint64)
        ordre = np.argsort(o_cle, kind="stable")
        occ, o_cle = occ[ordre], o_cle[ordre]
        # les lectures par (portée, nom), triées par début
        portee_occ = X.portee[A.calque[occ]].astype(np.uint64)
        l_cle = (portee_occ << np.uint64(32)) | nom[occ].astype(np.uint64)
        lo_ordre = np.lexsort((A.debut[occ], l_cle))
        l_occ, l_cle = occ[lo_ordre], l_cle[lo_ordre]
        l_debut = A.debut[l_occ]
        # les affectations `v = appel(…)` par (portée, nom), triées par fin
        aff = np.flatnonzero((A.type == X.t_affectation) & (X.cibles == 1))
        c, v = X.cible_de[aff], X.valeur_de[aff]
        m = (A.type[c] == t_nom) & (v > 0) & (A.type[v] == X.t_appel)
        aff, c, v = aff[m], c[m], v[m]
        a_cle = (X.portee[A.calque[aff]].astype(np.uint64) << np.uint64(32)) | nom[c].astype(np.uint64)
        a_ordre = np.lexsort((A.fin[aff], a_cle))
        aff, c, v, a_cle = aff[a_ordre], c[a_ordre], v[a_ordre], a_cle[a_ordre]
        A.textes(np.unique(nom[c]))
        for cote, k, fichier, octet in demandes:
            cle_ = (np.uint64(fichier) << np.uint64(32)) | np.uint64(octet)
            j = int(np.searchsorted(o_cle, cle_))
            if j >= len(o_cle) or o_cle[j] != cle_:
                bilan["lecture introuvable"] += 1
                continue
            n = int(occ[j])
            p = int(A.parent[n])
            if p and A.type[p] == t_attr and A.role[n] == r_objet:
                place = "⟨attribut.objet⟩"
            else:
                tp = A.types[A.type[p]] if p and A.type[p] >= 0 else "?"
                place = f"⟨{tp}.{A.roles[A.role[n]] if A.role[n] >= 0 else '?'}⟩"
            portee = np.uint64(X.portee[A.calque[n]])
            lo = int(np.searchsorted(a_cle, portee << np.uint64(32)))
            hi = int(np.searchsorted(a_cle, (portee + np.uint64(1)) << np.uint64(32)))
            debut_n = int(A.debut[n])
            dernieres: dict[int, int] = {}
            for i in range(lo, hi):
                if int(A.fin[aff[i]]) <= debut_n:
                    dernieres[int(a_cle[i])] = i              # triées par fin : la dernière affectation avant la lecture
            frais = {}
            for kc, i in dernieres.items():
                l_lo = int(np.searchsorted(l_cle, np.uint64(kc), "left"))
                l_hi = int(np.searchsorted(l_cle, np.uint64(kc), "right"))
                fin_a = int(A.fin[aff[i]])
                deb = l_debut[l_lo:l_hi]
                if np.any((deb >= fin_a) & (deb < debut_n)):
                    continue                                    # déjà lue depuis sa production
                f_ = int(X.fonction_de[v[i]])
                prod = X.ecrit(f_) if f_ else "?"
                frais[A.texte_de(int(nom[c[i]]))] = (prod, prod.rsplit(".", 1)[-1])
            ctx = dict(tenus[cote][k][0])
            ctx["place"], ctx["frais"] = place, frais
            sortie[cote][k] = (ctx, tenus[cote][k][1], tenus[cote][k][2])
            bilan[f"{cote} : lectures"] += 1
            bilan[f"{cote} : avec une variable fraîche visible"] += bool(frais)
            bilan[f"{cote} : l'attendu est une variable fraîche"] += tenus[cote][k][1] in frais
        journal(f"{base} : {time.time() - t0:.0f} s ; {dict(bilan)}")
        del A, X
    sortie = {c: [x for x in v if x is not None] for c, v in sortie.items()}
    with open(DONNEES / "portee-c0.pkl", "wb") as f:
        pickle.dump({"tenus27": sortie, "bilan": dict(bilan)}, f)
    journal("écrit portee-c0.pkl")


def commande_mesurer_c0(cas_voulus: set[str] | None) -> None:
    """Cas 27 et 34 avec les successions de C0 : les poids réglés sur CommitPackFT dev (grille), mesurés sur les autres côtés."""
    from connaissance.successions import Successions
    from tuteurs import g1_code_regles_takalaya as gt
    C, E = charger_tout()
    s.utiliser_successions(Successions())
    rng = random.Random(GRAINE + 1)

    def voulu(c: str) -> bool:
        return cas_voulus is None or c in cas_voulus

    def regler(tuteur, exemples, grille: list[dict]) -> tuple[dict, list]:
        essais = []
        for poids in grille:
            s.POIDS.update(poids)
            r = couverture(tuteur, exemples)
            essais.append((poids, {k: round(100 * v, 2) for k, v in r["couverture"].items()}))
        meilleur = max(essais, key=lambda x: (x[1]["1"] + x[1]["5"], x[1]["20"]))[0]
        s.POIDS.update(meilleur)
        journal(f"réglage : {meilleur} parmi {len(grille)} ; {essais[:3]}…")
        return meilleur, essais

    if voulu("27"):
        with open(DONNEES / "portee-c0.pkl", "rb") as f:
            P = pickle.load(f)
        par = {c: _ex(v) for c, v in P["tenus27"].items()}
        grille_frais = [{"27 frais": a, "27 C0": 0.0} for a in (0.0, 0.25, 0.5, 1.0, 1.5, 2.0, 3.0)]
        frais_seul, essais_f = regler(s.tuteur_portee_successions, par["cpft-dev"], grille_frais)
        r_frais = avant_apres("27 + fraîcheur (sans C0)", gt.tuteur_portee, s.tuteur_portee_successions, gt.temoin_portee, par)
        grille = [{"27 frais": a, "27 C0": b} for a in (0.0, 0.25, 0.5, 1.0, 1.5, 2.0) for b in (0.5, 1.0, 2.0, 3.0, 5.0)]
        meilleur, essais = regler(s.tuteur_portee_successions, par["cpft-dev"], grille)
        r = avant_apres("227 portée + C0", gt.tuteur_portee, s.tuteur_portee_successions, gt.temoin_portee, par)
        sous = {c: [e for e in v if e.contexte["frais"]] for c, v in par.items()}
        r_sous = avant_apres("227 (une variable fraîche visible)", gt.tuteur_portee, s.tuteur_portee_successions, gt.temoin_portee, sous)
        att = {c: [e for e in v if e.attendu in e.contexte["frais"]] for c, v in par.items()}
        r_att = avant_apres("227 (l'attendu est une variable fraîche)", gt.tuteur_portee, s.tuteur_portee_successions,
                            gt.temoin_portee, att)
        concret = cas_concret(gt.tuteur_portee, s.tuteur_portee_successions, att.get("cpft-test", []), rng,
                              filtre=lambda e: e.contexte["place"] != "⟨attribut.objet⟩",
                              decrire=lambda c: {"place": c["place"], "variables fraîches (nom: producteur)": {k: v[0] for k, v in
                                                                                                              c["frais"].items()},
                                                 "nombre de visibles": len(c["visibles"])})
        ecrire_avant_apres(227, "la portée, rangée par les successions de C0 (variables fraîches et place)", r, {
            "poids réglés sur cpft-dev": meilleur, "grille (cpft-dev, à 1 / 5 / 20)": essais,
            "fraîcheur seule, sans C0 (poids réglé sur cpft-dev)": {"poids": frais_seul, "mesure": r_frais, "grille": essais_f},
            "une variable fraîche visible": r_sous, "l'attendu est une variable fraîche": r_att, "bilan": P["bilan"],
            "cas concret": concret})

    if voulu("34"):
        par = {c: _ex(E["tenus"][c]["34"]) for c in gb.TENUS_A_PART if E["tenus"].get(c, {}).get("34")}
        grille = [{"34 C0": w, "34 ordre 0": o} for w in (0.0, 0.25, 0.5, 1.0, 2.0, 4.0) for o in (0.0, 1.0)]
        meilleur, essais = regler(s.tuteur_attributs_self_successions, par["cpft-dev"], grille)
        r = avant_apres("234 attributs de self + C1 + C0", g.tuteur_attributs_self, s.tuteur_attributs_self_successions,
                        g.temoin_attributs_self, par)
        r_c1 = avant_apres("234 (C1 seul, pour comparer)", g.tuteur_attributs_self, s.tuteur_attributs_self_types,
                           g.temoin_attributs_self, par)
        connus = {c: [e for e in v if any(LECTEUR_CONTEXTES(p) for p in e.contexte["classe"].get("producteurs", ()))]
                  for c, v in par.items()}
        r_k = avant_apres("234 (une base a un contexte C0)", g.tuteur_attributs_self, s.tuteur_attributs_self_successions,
                          g.temoin_attributs_self, connus)
        concret = cas_concret(s.tuteur_attributs_self_types, s.tuteur_attributs_self_successions, connus.get("cpft-test", []), rng,
                              decrire=lambda c: {"producteurs (bases écrites, classe)": c["classe"].get("producteurs"),
                                                 "posés dans __init__": sorted(c["classe"]["init"])[:8]})
        ecrire_avant_apres(234, "les attributs de self, avec C1 et les successions de C0 (attributs lus après la classe de base)", r, {
            "poids réglés sur cpft-dev": meilleur, "grille (cpft-dev, à 1 / 5 / 20)": essais, "C1 seul": r_c1,
            "une base (ou la classe) a un contexte C0": r_k, "cas concret (avant = C1 seul, après = C1 + C0)": concret})


# ═══════════════════════════════ cas 18 sur les opérations des commits ═══════════════════════════════

OPS_MAX = 400          # au-delà, le rendu après chaque opération coûte trop (2 commits sur 1 000 de CommitPackFT)


def sequences_de_commits(cote: str) -> list[dict]:
    """Les fichiers d'un côté, avec leurs opérations de référence et leurs deux textes : CommitPackFT (`operations_commitpackft.jsonl`,
    côté du partage du témoin) ou Cortex (`operations_git.jsonl`, les 100 commits de `partage-commits-20261101.json`, textes lus par
    `git show`)."""
    jeux = RACINE_POC / "data" / "jeux" / "code"
    sortie = []
    if cote.startswith("cpft-"):
        from connaissance.sources import lignes_commitpackft, partage_commitpackft
        cotes = partage_commitpackft()
        with open(jeux / "operations_commitpackft.jsonl", encoding="utf-8") as f:
            for ligne in f:
                d = json.loads(ligne)
                if cotes.get(d["numero"]) == cote[5:] and d.get("operations"):
                    sortie.append(d)
        lignes = lignes_commitpackft({d["numero"] for d in sortie})
        for d in sortie:
            d["avant"], d["apres"] = lignes[d["numero"]]["old_contents"], lignes[d["numero"]]["new_contents"]
        return sortie
    partage = json.loads((jeux / "partage-commits-20261101.json").read_text(encoding="utf-8"))
    voulus = {x["sha"] for c in ("dev", "test") for x in partage[c]}
    parents = {json.loads(x)["sha"]: json.loads(x)["parent"] for x in (jeux / "modifications_git.jsonl").open(encoding="utf-8")}
    with open(jeux / "operations_git.jsonl", encoding="utf-8") as f:
        for ligne in f:
            d = json.loads(ligne)
            if d["sha"] in voulus and d.get("operations"):
                d["avant"] = gb._git("show", f"{parents[d['sha']]}:{d['chemin']}")
                d["apres"] = gb._git("show", f"{d['sha']}:{d['chemin']}")
                sortie.append(d)
    return sortie


def rejouer_sequence(tk, d: dict) -> dict:
    """Une séquence d'opérations de référence : ses noms neufs, ses violations (lecture créée avant la définition), l'ordre proposé ;
    puis les deux ordres rejoués dans une version du fichier d'avant, le texte rendu après chaque opération qui change le texte, et
    les états « qui ne compilent pas » (un nom neuf lu sans être lié nulle part : `NameError`)."""
    from code_python.differences import Executeur, base_d_avant
    ops = d["operations"]
    noms_avant = s.noms_du_texte(d["avant"]) or set()
    t, fichier, _, _, _ = base_d_avant(tk, d["chemin"], d["avant"], d["apres"])
    r_ctx = t.role("attribut:contexte")

    def contexte_de(n):
        if not isinstance(n, int):
            return None
        return next((t.m.name(p) for r, p in t.m.parts(n) if r == r_ctx), None)
    info = s.definitions_et_lectures(ops, noms_avant, contexte_de)
    origine = list(range(len(ops)))
    propose = s.ordonner(ops, info)
    r = {"ops": len(ops), "noms neufs": len(info["neufs"]),
         "lus avant d'être définis (origine)": len(s.violations_de_creation(origine, info)),
         "lus avant d'être définis (proposé)": len(s.violations_de_creation(propose, info)) if propose else None,
         "cycle": propose is None, "déplacées": sum(a != b for a, b in zip(origine, propose)) if propose else None}
    for nom, seq in (("origine", origine), ("proposé", propose)):
        if seq is None:
            continue
        version = t.m.open_version(fichier)
        fautifs = rendus = illisibles = 0
        premier = None
        try:
            ex = Executeur(t, version)
            for i in seq:
                ex.appliquer_une(ops[i])
                if ops[i]["op"] not in ("créer", "créer_calque"):
                    texte = t.m.render_source(fichier, version)
                    rendus += 1
                    nd = s.noms_non_definis(texte, info["neufs"])
                    if nd is None:
                        illisibles += 1
                    elif nd:
                        fautifs += 1
                        premier = premier or sorted(nd)[0]
            final = t.m.render_source(fichier, version) == d["apres"]
            erreur = None
        except Exception as x:  # noqa: BLE001 — un refus de takalaya est un résultat
            final, erreur = False, f"{type(x).__name__}: {str(x)[:120]}"
        finally:
            t.m.drop_version(version)
        r[nom] = {"textes rendus": rendus, "états où un nom neuf est lu sans être lié": fautifs, "états illisibles": illisibles,
                  "texte final identique": final, "erreur": erreur, "premier nom fautif": premier}
    return r, info, propose


def exemples_de_pas(ops: list[dict], info: dict, seq: list[int], provenance: str) -> list[Exemple]:
    """Un exemple par pas d'une séquence : le contexte (opérations déjà faites ; `avant` = les contraintes du tuteur, `avant témoin` =
    celles du témoin : nœuds neufs créés et même place dans l'ordre), l'attendu = l'opération suivante de la séquence."""
    avant, avant_t = s.contraintes_d_ordre(ops, info), s.contraintes_d_ordre(ops, None)
    sortie, faites = [], set()
    for i in seq:
        sortie.append(Exemple({"ops": ops, "faites": frozenset(faites), "info": info, "avant": avant, "avant témoin": avant_t}, i,
                              provenance))
        faites.add(i)
    return sortie


def commande_ordre(cotes: list[str], limite: int | None) -> None:
    from code_python.vers_v3 import charger_takalaya_v3
    tk = charger_takalaya_v3()
    resultats = {}
    for cote in cotes:
        t0 = time.time()
        seqs = [d for d in sequences_de_commits(cote) if len(d["operations"]) <= OPS_MAX]
        if limite:
            seqs = seqs[:limite]
        lignes, pas_origine, pas_propose = [], [], []
        for k, d in enumerate(seqs):
            try:
                r, info, propose = rejouer_sequence(tk, d)
            except (SyntaxError, ValueError, RecursionError) as x:
                lignes.append({"erreur de base": type(x).__name__})
                continue
            r["provenance"] = f"{cote} {d.get('numero', d.get('sha', '')[:7])} {d['chemin']}"
            lignes.append(r)
            pas_origine += exemples_de_pas(d["operations"], info, list(range(len(d["operations"]))), r["provenance"])
            if propose:
                pas_propose += exemples_de_pas(d["operations"], info, propose, r["provenance"])
            if k % 200 == 0:
                journal(f"{cote} : {k} / {len(seqs)} ({time.time() - t0:.0f} s)")
        resultats[cote] = {"lignes": lignes, "pas origine": pas_origine, "pas proposé": pas_propose}
        journal(f"{cote} : {len(lignes)} séquences en {time.time() - t0:.0f} s")
    bilan = {}
    for cote, R in resultats.items():
        L = [x for x in R["lignes"] if "ops" in x]
        avec = [x for x in L if x["noms neufs"]]
        viol = [x for x in avec if x["lus avant d'être définis (origine)"]]

        def ok(x, nom, analyse=True, noms=True):
            y = x.get(nom)
            return bool(y) and y["texte final identique"] and not (noms and y["états où un nom neuf est lu sans être lié"]) \
                and not (analyse and y["états illisibles"])
        L_ok = [x for x in L if x["origine"]["texte final identique"]]
        b = {"séquences": len(R["lignes"]), "rejouables": len(L), "texte final identique (origine)": len(L_ok),
             "texte final identique (proposé)": sum(1 for x in L if x.get("proposé", {}).get("texte final identique")),
             "cycles (ordre impossible)": sum(1 for x in L if x["cycle"]),
             "avec un nom neuf": len(avec),
             "avec une lecture créée avant sa définition (origine)": len(viol),
             "lectures créées avant leur définition (origine, somme)": sum(x["lus avant d'être définis (origine)"] for x in avec),
             "lectures créées avant leur définition (proposé, somme)": sum(x["lus avant d'être définis (proposé)"] or 0 for x in avec),
             "noms : aucun état ne lit un nom neuf non lié (origine / proposé)":
                 [sum(1 for x in avec if ok(x, "origine", analyse=False)), sum(1 for x in avec if ok(x, "proposé", analyse=False))],
             "analyse : tous les états s'analysent (origine / proposé, toutes séquences)":
                 [sum(1 for x in L if ok(x, "origine", noms=False)), sum(1 for x in L if ok(x, "proposé", noms=False))],
             "compile : les deux (origine / proposé, toutes séquences)":
                 [sum(1 for x in L if ok(x, "origine")), sum(1 for x in L if ok(x, "proposé"))],
             "remis en ordre (origine ne compile pas → proposé compile, même texte final)": sum(
                 1 for x in L if not ok(x, "origine") and ok(x, "proposé")),
             "cassé (origine compile → proposé non)": sum(1 for x in L if ok(x, "origine") and not ok(x, "proposé")),
             "origine ne compile pas": sum(1 for x in L if not ok(x, "origine")),
             "proposé ne compile pas (exemples)": [(x["provenance"], x.get("proposé")) for x in L if not ok(x, "proposé")][:8],
             "états où un nom neuf est lu sans être lié (origine / proposé, somme)":
                 [sum(x["origine"]["états où un nom neuf est lu sans être lié"] for x in L),
                  sum(x.get("proposé", {}).get("états où un nom neuf est lu sans être lié", 0) for x in L)],
             "états illisibles (origine / proposé, somme)": [sum(x["origine"]["états illisibles"] for x in L),
                                                             sum(x.get("proposé", {}).get("états illisibles", 0) for x in L)],
             "opérations déplacées (médiane)": sorted(x["déplacées"] or 0 for x in L)[len(L) // 2] if L else 0}
        bilan[cote] = b
        journal(f"bilan {cote} : {json.dumps({k: v for k, v in b.items() if not isinstance(v, list)}, ensure_ascii=False)}")
    pas = {}
    for cote, R in resultats.items():
        pas[cote] = {"pas de l'ordre proposé (attendu = l'opération suivante corrigée)":
                     {"tuteur": couverture(s.tuteur_ordre_commit, R["pas proposé"]),
                      "témoin (toute opération dont les nœuds neufs existent)": couverture(s.temoin_ordre_commit, R["pas proposé"])},
                     "pas de l'ordre d'origine (présent = l'opération de référence est permise)":
                     {"tuteur": couverture(s.tuteur_ordre_commit, R["pas origine"]),
                      "témoin": couverture(s.temoin_ordre_commit, R["pas origine"])}}
        journal(f"pas {cote} : {json.dumps({k: {t: [round(100 * v['couverture'][x], 1) for x in ('1', '5', '20')] + [round(100 * v['présent dans la liste'], 1), v['taille_liste']['médiane']] for t, v in d.items()} for k, d in pas[cote].items()}, ensure_ascii=False)}")
    principal = "cpft-test" if "cpft-test" in pas else next(iter(pas))
    cas = next((x for x in resultats[principal]["lignes"] if "ops" in x and x["lus avant d'être définis (origine)"]
                and x.get("proposé", {}).get("texte final identique") and x["ops"] <= 20), None)
    ecrire_mesure("code", 318, "l'ordre des opérations d'un commit (définition avant lecture, import avant appel)",
                  pas[principal]["pas de l'ordre proposé (attendu = l'opération suivante corrigée)"]["tuteur"],
                  {"jeu principal": principal, "séquences (bilan par côté)": bilan, "pas (couverture par côté)": pas,
                   "définition": "une lecture d'un nom NEUF (lié par le commit, absent du fichier d'avant) ne peut être créée ni montrée "
                                 "avant sa définition ; un état « compile » quand aucun nom neuf n'y est lu sans être lié nulle part",
                   "cas concret (séquence)": cas, "opérations max par séquence": OPS_MAX})
    with open(DONNEES / "ordre-commits.pkl", "wb") as f:
        pickle.dump({c: R["lignes"] for c, R in resultats.items()}, f)


# ═══════════════════════════════ cas 8 (suite) : renommer, changer un type de retour ═══════════════════════════════

def appels_changes(avant: str, apres: str, nom_avant: str, nom_apres: str) -> list[int] | None:
    """L'attendu du cas 8 (d) : les lignes (fichier d'avant) des appels de la fonction dont l'INSTRUCTION qui les contient a changé dans
    le commit (appariés dans l'ordre du texte ; rien si le nombre d'appels a changé)."""
    from tuteurs.g1_code_regles_takalaya import appels_par_nom
    try:
        A, B = g.Fichier(avant), g.Fichier(apres)
    except (SyntaxError, ValueError, RecursionError):
        return None
    ca, cb = appels_par_nom(A.arbre, nom_avant), appels_par_nom(B.arbre, nom_apres)
    if len(ca) != len(cb):
        return None

    def instruction(n):
        while n is not None and not isinstance(n, ast.stmt):
            n = n._parent
        return n

    def forme(n):
        return ast.dump(instruction(n)).replace(f"'{nom_apres}'", f"'{nom_avant}'")
    return sorted({x.lineno for x, y in zip(ca, cb) if forme(x) != forme(y) and not isinstance(instruction(x), g.DEFS + (ast.ClassDef,))})


def paires_de_fichiers(cote: str) -> list[dict]:
    """[{provenance, avant, après, chemin, (autres : {chemin: texte d'avant} pour Cortex)}] : CommitPackFT (un fichier par commit) ou les
    fichiers modifiés des 100 commits de Cortex du partage, avec tous les `.py` de `poc/` au commit parent (pour les usages ailleurs)."""
    if cote == "cpft-tous":                     # tous les côtés, lus au fil du fichier (le tuteur n'a aucun compte : rien ne fuit)
        from code_python.jeu_operations import LICENCES_PERMISSIVES
        from connaissance.sources import DONNEES_COMMITPACKFT

        def flux():
            with DONNEES_COMMITPACKFT.open(encoding="utf-8") as f:
                for k, ligne in enumerate(f):
                    l = json.loads(ligne)
                    if l["license"] in LICENCES_PERMISSIVES and l["old_file"] == l["new_file"] and l["old_contents"] \
                            and l["new_contents"]:
                        yield {"provenance": f"CommitPackFT ligne {k} {l['new_file']}", "avant": l["old_contents"],
                               "apres": l["new_contents"], "chemin": l["new_file"]}
        return flux()
    if cote.startswith("cpft-"):
        from connaissance.sources import lignes_commitpackft, partage_commitpackft
        cotes = partage_commitpackft()
        lignes = lignes_commitpackft({n for n, c in cotes.items() if c == cote[5:]})
        return [{"provenance": f"CommitPackFT ligne {k} {l['new_file']}", "avant": l["old_contents"], "apres": l["new_contents"],
                 "chemin": l["new_file"]} for k, l in sorted(lignes.items())
                if l["old_file"] == l["new_file"] and l["old_contents"] and l["new_contents"]]
    jeux = RACINE_POC / "data" / "jeux" / "code"
    partage = json.loads((jeux / "partage-commits-20261101.json").read_text(encoding="utf-8"))
    sortie = []
    for c in ("dev", "test"):
        for fiche in partage[c]:
            p, sha = fiche["parent"], fiche["sha"]
            tous = [x for x in gb._git("ls-tree", "-r", "--name-only", p, "poc/").split() if x.endswith(".py")]
            autres = {}
            for chemin in fiche["fichiers_M"]:
                if not chemin.endswith(".py"):
                    continue
                sortie.append({"provenance": f"Cortex {sha[:7]} ({c}) {chemin}", "avant": gb._git("show", f"{p}:{chemin}"),
                               "apres": gb._git("show", f"{sha}:{chemin}"), "chemin": chemin, "commit": sha, "parent": p,
                               "fichiers_M": fiche["fichiers_M"], "tous": tous, "autres": autres})
    return sortie


def usages_ailleurs(d: dict, r: dict, cache: dict) -> tuple[list, list]:
    """Cortex, une définition du premier niveau renommée : dans les autres fichiers de `poc/` (au commit parent), les lignes qui
    l'importent (`from module import ancien`) et ses usages liés à cet import, et les `module.ancien` ; ce que le commit y a renommé
    (fichiers modifiés seulement). Rend (options, attendus) en (fichier, ligne)."""
    module = ty.module_du_fichier("cortex", d["chemin"])
    options, attendus = [], []
    for y in d["tous"]:
        if y == d["chemin"]:
            continue
        if (d["parent"], y) not in cache:
            cache[(d["parent"], y)] = gb._git("show", f"{d['parent']}:{y}")
        texte = cache[(d["parent"], y)]
        if r["ancien"] not in texte:
            continue
        try:
            F = g.Fichier(texte, y)
        except (SyntaxError, ValueError, RecursionError):
            continue
        lies = False
        modules = set()
        for n in ast.walk(F.arbre):
            if isinstance(n, ast.ImportFrom) and n.module and (n.module == module or n.module.endswith("." + module)):
                if any(a.name == r["ancien"] and not a.asname for a in n.names):
                    lies = True
                    options.append((y, n.lineno))
            if isinstance(n, ast.Import):
                modules |= {a.asname or a.name for a in n.names if a.name == module}
            if isinstance(n, ast.ImportFrom) and n.module and module.startswith(n.module + "."):
                modules |= {a.asname or a.name for a in n.names if module == n.module + "." + a.name}
        for n in ast.walk(F.arbre):
            if lies and isinstance(n, ast.Name) and n.id == r["ancien"]:
                options.append((y, n.lineno))
            elif isinstance(n, ast.Attribute) and n.attr == r["ancien"] and g.texte_pointe(n.value) in modules:
                options.append((y, n.lineno))
        if y in d["fichiers_M"]:
            apres = gb._git("show", f"{d['commit']}:{y}")
            attendus += [(y, k) for k in s.lignes_renommees(texte, apres, r["ancien"], r["nouveau"])]
    return sorted(set(options)), attendus


def commande_cas8(cotes: list[str]) -> None:
    from tuteurs import g1_code_regles_takalaya as gt
    rng = random.Random(GRAINE + 8)
    resultat_r, resultat_t, bilans = {}, {}, {}
    cache: dict = {}
    for cote in cotes:
        t0 = time.time()
        ex_r, ex_t = [], []
        b = Counter()
        for d in paires_de_fichiers(cote):
            try:
                F = g.Fichier(d["avant"], d["chemin"])
                Fb = g.Fichier(d["apres"], d["chemin"])
            except (SyntaxError, ValueError, RecursionError):
                continue
            b["fichiers"] += 1
            # (c) les renommages
            for r in s.renommages(d["avant"], d["apres"]):
                b["renommages " + r["sorte"]] += 1
                attendus = s.lignes_renommees(d["avant"], d["apres"], r["ancien"], r["nouveau"])
                etendue = s.etendue_du_renommage(F, r)
                if etendue is not None:
                    attendus = [k for k in attendus if k in etendue]
                exacts, second = s.usages_lies(F, r)
                tout = sorted(s.lignes_du_nom(d["avant"], r["ancien"]))
                ctx = {"exacts": exacts, "même nom": second, "toutes les lignes du nom": tout, "renommage": r}
                multi = "autres" in d
                if multi:
                    ctx = {"exacts": [(d["chemin"], k) for k in exacts], "même nom": [(d["chemin"], k) for k in second],
                           "toutes les lignes du nom": [(d["chemin"], k) for k in tout], "renommage": r}
                    attendus = [(d["chemin"], k) for k in attendus]
                    if r["sorte"] == "définition":
                        o, a = usages_ailleurs(d, r, cache)
                        ctx["exacts"] += o
                        attendus += a
                        b["lignes renommées dans d'autres fichiers"] += len(a)
                        for y in d["tous"]:
                            if y != d["chemin"] and r["ancien"] in cache.get((d["parent"], y), ""):
                                ctx["toutes les lignes du nom"] += [(y, k) for k in s.lignes_du_nom(cache[(d["parent"], y)],
                                                                                                    r["ancien"])]
                if not attendus:
                    b["renommages sans ligne réécrite"] += 1
                    continue
                b["précision : options exactes"] += len(ctx["exacts"])
                b["précision : options exactes réécrites"] += len(set(ctx["exacts"]) & set(attendus))
                b["précision : lignes du témoin"] += len(ctx["toutes les lignes du nom"])
                b["précision : lignes du témoin réécrites"] += len(set(ctx["toutes les lignes du nom"]) & set(attendus))
                for a in attendus:
                    ex_r.append(Exemple(ctx, a, f"{d['provenance']} : {r['sorte']} {r['ancien']} → {r['nouveau']}"))
            # (d) le type de retour qui change
            da, db = s.definitions_qualifiees(F.arbre), s.definitions_qualifiees(Fb.arbre)
            for q, f in da.items():
                f2 = db.get(q)
                if not isinstance(f, g.DEFS) or not isinstance(f2, g.DEFS) or not s.retour_change(f, f2):
                    continue
                b["retours changés"] += 1
                emploi, ignore = s.appelants(F, f.name)
                if not emploi and not ignore:
                    b["retours changés sans appel dans le fichier"] += 1
                    continue
                attendus = appels_changes(d["avant"], d["apres"], f.name, f.name)
                if not attendus:
                    b["retours changés sans appelant réécrit"] += 1
                    continue
                ctx = {"emploi": emploi, "ignoré": ignore, "fonction": q, "avant": s.forme_du_retour(f), "après": s.forme_du_retour(f2)}
                b["précision : appels qui emploient le résultat"] += len(set(emploi))
                b["précision : … réécrits"] += len(set(emploi) & set(attendus))
                b["précision : appels ignorés"] += len(set(ignore))
                b["précision : appels ignorés réécrits"] += len(set(ignore) & set(attendus))
                for a in attendus:
                    ex_t.append(Exemple(ctx, a, f"{d['provenance']} : {q} rendait {sorted(ctx['avant'][1])}, "
                                                f"rend {sorted(ctx['après'][1])}"))
        resultat_r[cote] = {"tuteur": couverture(s.tuteur_renommer, ex_r), "témoin (chaque ligne où le nom est écrit)":
                            couverture(s.temoin_renommer, ex_r)} if ex_r else {}
        resultat_t[cote] = {"tuteur": couverture(s.tuteur_type_de_retour, ex_t), "témoin (chaque appel de la fonction)":
                            couverture(s.temoin_type_de_retour, ex_t)} if ex_t else {}
        b["exemples (c)"], b["exemples (d)"] = len(ex_r), len(ex_t)
        bilans[cote] = dict(b)
        cr = next((e for e in rng.sample(ex_r, len(ex_r)) if len(e.contexte["toutes les lignes du nom"]) > len(e.contexte["exacts"])), None) \
            if ex_r else None
        ct = next((e for e in rng.sample(ex_t, len(ex_t)) if e.contexte["ignoré"]), ex_t[0] if ex_t else None) if ex_t else None
        bilans[cote]["cas concret (c)"] = {"provenance": cr.provenance, "attendu": cr.attendu, "options exactes": cr.contexte["exacts"][:12],
                                           "même nom": cr.contexte["même nom"][:8], "témoin": cr.contexte["toutes les lignes du nom"][:12]} \
            if cr else None
        bilans[cote]["cas concret (d)"] = {"provenance": ct.provenance, "attendu": ct.attendu, "emploi": ct.contexte["emploi"],
                                           "ignoré": ct.contexte["ignoré"]} if ct else None
        journal(f"8 {cote} ({time.time() - t0:.0f} s) : {json.dumps({k: v for k, v in b.items()}, ensure_ascii=False)} ; renommer "
                f"{json.dumps({k: [round(100 * v['couverture'][x], 1) for x in ('1', '5', '20')] + [round(100 * v['présent dans la liste'], 1), v['taille_liste']['médiane']] for k, v in resultat_r[cote].items()}, ensure_ascii=False)} ; retour "
                f"{json.dumps({k: [round(100 * v['couverture'][x], 1) for x in ('1', '5', '20')] + [round(100 * v['présent dans la liste'], 1), v['taille_liste']['médiane']] for k, v in resultat_t[cote].items()}, ensure_ascii=False)}")
    principal = "cpft-test" if resultat_r.get("cpft-test") else next(c for c in resultat_r if resultat_r[c])
    ecrire_mesure("code", 308, "conséquences obligatoires : renommer une définition (les usages liés à elle)",
                  resultat_r[principal]["tuteur"], {"jeu principal": principal, "par côté": resultat_r, "bilans": bilans,
                                                    "attendu": "les lignes du fichier d'avant que le commit a réécrites, le nom remplacé"})
    principal = "cpft-test" if resultat_t.get("cpft-test") else next(c for c in resultat_t if resultat_t[c])
    ecrire_mesure("code", 408, "conséquences obligatoires : changer ce que rend une fonction (les appelants qui emploient le résultat)",
                  resultat_t[principal]["tuteur"], {"jeu principal": principal, "par côté": resultat_t, "bilans": bilans,
                                                    "attendu": "les appels dont l'instruction a changé dans le commit"})


def LECTEUR_CONTEXTES(producteur: str) -> bool:
    """Le producteur a-t-il un contexte d'ordre 2 ou 1 attesté dans C0 (sorte b.) ?"""
    return bool(s.LECTEUR_C0.attestes("b.", 2, producteur) or s.LECTEUR_C0.attestes("b.", 1, producteur.rsplit(".", 1)[-1]))


def main() -> None:
    p = argparse.ArgumentParser(description="le banc de G1 b")
    p.add_argument("commande", choices=["comptes", "exemples", "mesurer", "portee", "mesurer-c0", "ordre", "cas8"])
    p.add_argument("--cotes", nargs="*", default=["cpft-test", "cortex"])
    p.add_argument("--ouvriers", type=int, default=2)
    p.add_argument("--limite", type=int, default=None)
    p.add_argument("--cas", nargs="*", default=None)
    a = p.parse_args()
    if a.commande == "comptes":
        commande_comptes(a.ouvriers, a.limite)
    elif a.commande == "exemples":
        commande_exemples()
    elif a.commande == "portee":
        commande_portee()
    elif a.commande == "mesurer-c0":
        commande_mesurer_c0(set(a.cas) if a.cas else None)
    elif a.commande == "ordre":
        commande_ordre(a.cotes, a.limite)
    elif a.commande == "cas8":
        commande_cas8(a.cotes)
    else:
        commande_mesurer(set(a.cas) if a.cas else None)


if __name__ == "__main__":
    main()
