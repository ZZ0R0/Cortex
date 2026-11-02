"""PLAN-FUSION F4 : la mesure en boucle fermée du pilote à graphe sur les trous (dev et test), contre la borne de P3 et deux témoins.

À quoi ça sert : l'imitation (`code_trous_reseau.evaluer`) force les décisions d'avant sur le corrigé ; ici le pilote joue seul les trois
pas d'un trou — le squelette (types, attributs, enfants jusqu'à FIN, sous le masque des règles du schéma), les feuilles visibles (pointer
une définition ou ⟨ailleurs⟩), la copie (pointer la feuille d'un candidat ou ⟨texte⟩) — et le résultat est comparé à la cible.

Les mesures, sur un trou :
- **squelette juste** : mêmes types, rôles et attributs décidés que la cible, nœud par nœud en ordre préfixe ;
- **arbre identique** (strict) : squelette juste, tous les attributs de la cible (même ceux que le pilote ne décide pas : `multiligne`…), et
  chaque feuille de texte avec exactement la valeur de la cible — ⟨texte⟩ n'est jamais juste ;
- **reconstruit sans lettre libre** (comparable à la borne de P3, 94,8 %) : squelette juste ; chaque feuille d'origine portée, import, copie
  ou littéral égal pointée avec la bonne valeur ; chaque feuille littéral édité ou nom nouveau répondue ⟨texte⟩ (le pilote sait qu'il faut
  écrire : P3 compte (e) comme reconstructible, l'édition de littéral est hors de ce pas) ; aucune feuille irréductible (un trou qui en a une
  est un échec, comme dans la borne) ;
- **feuilles justes par origine** : sur les trous au squelette juste (les feuilles s'alignent), la part des feuilles de chaque origine dont la
  valeur est la bonne.

Les témoins : (a) **sans copie** — le même réseau, le pas 3 joué sur un calque sans aucun candidat de copie (les membres de module restent) ;
(b) **règle** — le squelette et les feuilles visibles du pilote, puis pour chaque feuille vide la valeur du PREMIER candidat de copie à cette
place (ordre : fichier, puis dépôt, puis corpus ; places ancrées décroissantes), ⟨texte⟩ s'il n'y en a pas.

Lancement : `cd poc && ./lancer.sh ../.venv/bin/python -m pilote.code_trous_mesurer mesurer --modele data/modeles/pilote-trous-g2m.pt --cote dev
--ouvriers 6` ; lire des trous joués : `… code_trous_mesurer lire --nom trous-graphe.pilote-trous-g2m.dev`.
"""

from __future__ import annotations

import argparse
import copy
import json
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

RACINE_POC = Path(__file__).resolve().parent.parent
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from pilote.code_trous import (ABSENT, AILLEURS, DOSSIER, FIN, TEXTE, CalqueDeTrou, Monde, decisions_de_copie, decisions_des_feuilles,  # noqa: E402
                               squelette_de_la_cible)

NOEUDS_MAX_SQUELETTE = 16
ENFANTS_MAX = 12
ORIGINES_POINTEES = ("portée", "import", "copie", "littéral égal")
MESURES = RACINE_POC / "data" / "mesures"
VARIANTES = ("modèle", "sans copie", "règle", "oracle : modèle", "oracle : sans copie", "oracle : règle")


def origine_fine(fe: dict) -> str:
    if fe["origine"] == "littéral":
        return "littéral édité" if fe.get("sous") == "édité" else "littéral égal"
    return fe["origine"]


# ═══════════════════════════════ le squelette joué décision par décision ═══════════════════════════════

def squelette_interactif(regles, v, site_role: str, site_ligne: int):
    """Un générateur : rend une décision (sorte, contexte, nœud, candidats, étiquettes), reçoit l'indice choisi, et construit le squelette
    (la même grammaire que `code_trous.decisions_du_squelette`). À la fin, `StopIteration.value` est le squelette (liste en ordre préfixe)."""
    sq: list[dict] = []

    def noeud(role: str, prof: int):
        base = role.split("#")[0]
        types = regles.types_acceptes(base) or regles.par_famille["expression"]
        k = yield (v.id("décision:type"), v.id(f"rôle:{base}"), site_ligne, [(-1, v.id(f"type:{t}"), 0) for t in types], types)
        type_ = types[k]
        n = {"type": type_, "rôle": role, "attributs": {}, "enfants": [], "feuilles": [], "profondeur": prof}
        i = len(sq)
        sq.append(n)
        for cle_ in regles.attributs.get(type_, []):
            valeurs = regles.valeurs.get(f"{type_}|{cle_}", [])
            k = yield (v.id("décision:attr"), v.id(f"attrclé:{cle_}"), site_ligne,
                       [(-1, v.id(f"attr:{cle_}={x}"), 0) for x in valeurs] + [(-1, ABSENT, 0)], valeurs + [None])
            if k < len(valeurs):
                try:
                    n["attributs"][cle_] = eval(valeurs[k])  # noqa: S307 — les reprs de l'inventaire : chaînes, booléens, entiers, listes
                except Exception:  # noqa: BLE001
                    n["attributs"][cle_] = valeurs[k]
        variantes = regles.cles_de_feuille(type_)
        cles = variantes[0]
        if len(variantes) > 1:
            k = yield (v.id("décision:feuilles"), v.id(f"type:{type_}"), site_ligne, [(-1, v.id("feuilles:" + ",".join(x)), 0) for x in variantes], variantes)
            cles = variantes[k]
        n["feuilles"] = [{"clé": c, "valeur": None, "ligne": None} for c in cles]
        roles = regles.roles_de(type_)
        uses: Counter = Counter()
        rangs: Counter = Counter()
        while len(n["enfants"]) < ENFANTS_MAX and len(sq) < NOEUDS_MAX_SQUELETTE:
            permis = [r for r, ordonne in roles.items() if ordonne or uses[r] == 0]
            k = yield (v.id("décision:enfant"), v.id(f"type:{type_}"), site_ligne, [(-1, v.id(f"rôle:{r}"), 0) for r in permis] + [(-1, FIN, 0)], permis + ["FIN"])
            if k >= len(permis):
                break
            r = permis[k]
            uses[r] += 1
            rangs[r] += 1
            role_enfant = f"{r}#{rangs[r]}" if roles[r] else r
            n["enfants"].append(len(sq))
            yield from noeud(role_enfant, prof + 1)
        return i

    yield from noeud(site_role, 0)
    return sq


def jouer_decisions(decodeur, generateur) -> list[dict]:
    """Déroule un générateur de décisions avec le décodeur du réseau ; rend la valeur finale du générateur."""
    try:
        d = next(generateur)
        while True:
            sorte, contexte, noeud, cands, _ = d
            k = decodeur.choisir(sorte, contexte, noeud, cands)
            d = generateur.send(k)
    except StopIteration as fin:
        return fin.value


# ═══════════════════════════════ un trou joué ═══════════════════════════════

def comparer_squelettes(sq: list[dict], cible: list[dict], regles) -> tuple[bool, bool]:
    """(juste sur les attributs décidés, juste strict : tous les attributs de la cible)."""
    if len(sq) != len(cible):
        return False, False
    juste, strict = True, True
    for a, b in zip(sq, cible):
        if a["type"] != b["type"] or a["rôle"] != b["rôle"] or a["enfants"] != b["enfants"] or [f["clé"] for f in a["feuilles"]] != [f["clé"] for f in b["feuilles"]]:
            return False, False
        decides = regles.attributs.get(b["type"], [])
        for k in decides:
            if repr(a["attributs"].get(k)) != repr(b["attributs"].get(k)) and not (k not in a["attributs"] and k not in b["attributs"]):
                juste = False
        if {k: repr(x) for k, x in a["attributs"].items()} != {k: repr(x) for k, x in b["attributs"].items()}:
            strict = False
    return juste, juste and strict


def jouer_feuilles(monde: Monde, reseau, calque: CalqueDeTrou, sq: list[dict], cible: list[dict], roles_max: int, appareil, sq_juste: bool,
                   sq_strict: bool, comptes: dict) -> tuple[dict, dict]:
    """Les pas 2 et 3 joués sur un squelette donné (celui du réseau, ou celui du corrigé) : les feuilles visibles par le réseau, puis les
    trois variantes du pas 3 (réseau avec copies, réseau sans copies, règle du premier candidat) ; rend (verdicts par variante, temps)."""
    from pilote.code_trous_reseau import Decodeur
    v = monde.vocabulaire
    t1 = time.perf_counter()
    calque.poser_squelette(sq)
    dec = Decodeur(reseau, calque.lignes(), calque.aretes_tableau(), roles_max, appareil)
    remplies: list[int] = []
    feuilles = [(i, fe) for i, n in enumerate(sq) for fe in n["feuilles"]]
    for i, fe in feuilles:
        cands_lignes = calque.candidats_visibles(remplies)
        cands = [(k, 0, 0) for k in cands_lignes] + [(-1, AILLEURS, 0)]
        k = dec.choisir(v.id("décision:feuille"), v.id(f"clé:{fe['clé']}"), sq[i]["ligne"], cands)
        if k < len(cands_lignes):
            fe["valeur"] = calque.noeuds[cands_lignes[k]].valeur
            fe["ligne"] = cands_lignes[k]
            fe["voie"] = "visible"
            remplies.append(sq[i]["ligne"])
    t_pas2 = time.perf_counter() - t1
    vides = [(i, fe) for i, fe in feuilles if fe.get("valeur") is None]
    variantes = {"modèle": copy.deepcopy(sq), "sans copie": copy.deepcopy(sq), "règle": copy.deepcopy(sq)}
    t2 = time.perf_counter()
    if vides:
        sans = calque.cloner()
        c = calque.ajouter_copies(avec_copie=True)
        comptes.update({"copies": c["candidats"], "membres": c["membres"], "ms_copies": c["ms_egalites"]})
        calque.poser_squelette(sq)
        dec = Decodeur(reseau, calque.lignes(), calque.aretes_tableau(), roles_max, appareil)
        for i, fe in vides:
            j = sq[i]["feuilles"].index(fe)
            fe_m, fe_r = variantes["modèle"][i]["feuilles"][j], variantes["règle"][i]["feuilles"][j]
            paires = calque.candidats_de_copie(i, fe["clé"])
            cands = [(k, 0, min(e, 63)) for k, e in paires] + [(-1, TEXTE, 0)]
            k = dec.choisir(v.id("décision:copie"), v.id(f"clé:{fe['clé']}"), sq[i]["ligne"], cands)
            if k < len(paires):
                fe_m["valeur"] = calque.noeuds[paires[k][0]].valeur
                fe_m["voie"] = "copie" if calque.noeuds[paires[k][0]].ligne[0] == 2 else "membre"
            premiers = [(kk, e) for kk, e in paires if calque.noeuds[kk].ligne[0] == 2]
            if premiers:
                fe_r["valeur"] = calque.noeuds[premiers[0][0]].valeur
                fe_r["voie"] = "règle"
        comptes["nœuds"] = len(calque.noeuds)
        comptes["arêtes"] = len(calque.aretes)
        sans.ajouter_copies(avec_copie=False)
        sans.poser_squelette(sq)
        dec = Decodeur(reseau, sans.lignes(), sans.aretes_tableau(), roles_max, appareil)
        for i, fe in vides:
            fe_s = variantes["sans copie"][i]["feuilles"][sq[i]["feuilles"].index(fe)]
            paires = [(kk, 0) for kk in sans.membres.get(sq[i]["ligne"], [])]
            cands = [(kk, 0, 0) for kk, _ in paires] + [(-1, TEXTE, 0)]
            k = dec.choisir(v.id("décision:copie"), v.id(f"clé:{fe['clé']}"), sq[i]["ligne"], cands)
            if k < len(paires):
                fe_s["valeur"] = sans.noeuds[paires[k][0]].valeur
                fe_s["voie"] = "membre"
    t_pas3 = time.perf_counter() - t2
    verdicts = {nom: verdict(sq_v, cible, sq_juste, sq_strict) for nom, sq_v in variantes.items()}
    return verdicts, {"pas 2": t_pas2 * 1e3, "pas 3 (trois variantes)": t_pas3 * 1e3}, variantes["modèle"]


def jouer_trou(monde: Monde, reseau, trou: dict, roles_max: int, appareil="cpu") -> dict:
    """Le pas 1 joué par le réseau (son squelette), puis les pas 2 et 3 sur CE squelette (variantes « modèle », « sans copie », « règle »),
    et les pas 2 et 3 sur le squelette du CORRIGÉ (variantes « oracle : … » : le choix des feuilles seul, comparable à la borne de P3, qui
    suppose la structure connue) ; rend le verdict et les détails (squelette, feuilles, temps)."""
    from pilote.code_trous_reseau import Decodeur
    v, regles = monde.vocabulaire, monde.regles
    t0 = time.perf_counter()
    calque = CalqueDeTrou(monde, trou)
    t_construction = time.perf_counter() - t0
    cible = trou["cible"]
    initial = calque.cloner()
    t1 = time.perf_counter()
    dec = Decodeur(reseau, calque.lignes(), calque.aretes_tableau(), roles_max, appareil)
    sq = jouer_decisions(dec, squelette_interactif(regles, v, trou["trou"]["rôle"], calque.marque))
    t_pas1 = time.perf_counter() - t1
    sq_juste, sq_strict = comparer_squelettes(sq, cible, regles)
    comptes = {"copies": 0, "membres": 0, "nœuds": len(calque.noeuds), "arêtes": len(calque.aretes), "ms_copies": 0.0}
    verdicts, temps, sq_final = jouer_feuilles(monde, reseau, calque, sq, cible, roles_max, appareil, sq_juste, sq_strict, comptes)
    sq_oracle = squelette_de_la_cible(cible)
    for n in sq_oracle:
        for fe in n["feuilles"]:
            fe.pop("cible", None)                      # le réseau ne voit pas la valeur ; le verdict la relit dans la cible
    comptes_o = dict(comptes)
    verdicts_o, temps_o, _ = jouer_feuilles(monde, reseau, initial, sq_oracle, cible, roles_max, appareil, True, True, comptes_o)
    for nom, vd in verdicts_o.items():
        verdicts[f"oracle : {nom}"] = vd
    return {"id": trou["id"], "sorte": trou["trou"]["sorte"], "taille": trou["trou"]["taille"], "base": trou["base"],
            "reconstructible": trou["reconstructible"], "squelette juste": sq_juste, "squelette strict": sq_strict,
            "verdicts": verdicts, "squelette": sq_final, "comptes": comptes,
            "ms": {"construction": t_construction * 1e3, "pas 1": t_pas1 * 1e3, **temps, "oracle pas 2 + 3": (temps_o["pas 2"] + temps_o["pas 3 (trois variantes)"]),
                   "total": (time.perf_counter() - t0) * 1e3}}


def verdict(sq: list[dict], cible: list[dict], sq_juste: bool, sq_strict: bool) -> dict:
    """Strict (arbre identique), sans lettre libre (voir l'en-tête), et les feuilles par origine fine."""
    feuilles_c = [(fe, i) for i, n in enumerate(cible) for fe in n["feuilles"]]
    par_origine: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    if not sq_juste:
        for fe, _ in feuilles_c:
            par_origine[origine_fine(fe)][0] += 1
        return {"strict": False, "sans lettre libre": False, "feuilles": {k: v for k, v in par_origine.items()}, "feuilles justes": 0,
                "feuilles": len(feuilles_c), "par origine": dict(par_origine)}
    feuilles_m = [fe for n in sq for fe in n["feuilles"]]
    strict, sans_lettre, justes = sq_strict, True, 0
    for (fc, _), fm in zip(feuilles_c, feuilles_m):
        o = origine_fine(fc)
        par_origine[o][0] += 1
        egal = fm.get("valeur") is not None and fm["valeur"] == fc["valeur"]
        if egal:
            par_origine[o][1] += 1
            justes += 1
        else:
            strict = False
        if o in ORIGINES_POINTEES:
            sans_lettre &= egal
        elif o in ("littéral édité", "nom_nouveau"):
            sans_lettre &= fm.get("valeur") is None or egal
        else:                                                   # irréductible : le trou n'est pas reconstructible
            sans_lettre = False
    return {"strict": strict, "sans lettre libre": sans_lettre, "feuilles justes": justes, "feuilles": len(feuilles_c), "par origine": dict(par_origine)}


# ═══════════════════════════════ la mesure d'un côté ═══════════════════════════════

def _ouvrier(args) -> list[dict]:
    chemin_modele, cote, numeros, appareil = args
    import torch
    torch.set_num_threads(1)
    from pilote.code_trous_reseau import charger_modele
    monde = Monde()
    reseau, d = charger_modele(Path(chemin_modele), appareil)
    roles_max = reseau.config["roles_d_arete"] - 1
    sortie = []
    for debut in range(0, len(numeros), 128):
        for trou in monde.jeu.lire(numeros[debut:debut + 128]):
            try:
                r = jouer_trou(monde, reseau, trou, roles_max, appareil)
            except Exception as e:  # noqa: BLE001
                r = {"id": trou["id"], "sorte": trou["trou"]["sorte"], "taille": trou["trou"]["taille"], "base": trou["base"], "erreur": repr(e)[:200],
                     "reconstructible": trou["reconstructible"], "squelette juste": False, "squelette strict": False,
                     "verdicts": {k: {"strict": False, "sans lettre libre": False, "feuilles justes": 0, "feuilles": 0, "par origine": {}}
                                  for k in VARIANTES}, "comptes": {}, "ms": {}}
            r["numéro"] = int(trou["numéro"])
            sortie.append(r)
    return sortie


def pourcent(a, b) -> float:
    return round(100 * a / b, 1) if b else 0.0


def resumer(resultats: list[dict]) -> dict:
    """Les tableaux : en tout et par variante, par sorte, par taille, par base ; feuilles par origine ; coût."""
    n = len(resultats)
    def bloc(rs: list[dict]) -> dict:
        n = len(rs)
        rec = sum(1 for r in rs if r["reconstructible"])
        d = {"trous": n, "reconstructibles (borne)": pourcent(rec, n), "squelette juste": pourcent(sum(r["squelette juste"] for r in rs), n),
             "squelette strict": pourcent(sum(r["squelette strict"] for r in rs), n)}
        for var in VARIANTES:
            d[f"{var} : arbre identique"] = pourcent(sum(r["verdicts"][var]["strict"] for r in rs), n)
            d[f"{var} : sans lettre libre"] = pourcent(sum(r["verdicts"][var]["sans lettre libre"] for r in rs), n)
        for var in ("modèle", "oracle : modèle"):
            d[f"{var} : sans lettre libre parmi les reconstructibles"] = pourcent(sum(r["verdicts"][var]["sans lettre libre"] for r in rs if r["reconstructible"]), rec)
        return d
    sortie = {"tout": bloc(resultats)}
    for cle_, nom in (("sorte", "par sorte"), ("taille", "par taille"), ("base", "par base")):
        groupes = defaultdict(list)
        for r in resultats:
            groupes[r[cle_]].append(r)
        sortie[nom] = {str(k): bloc(v) for k, v in sorted(groupes.items(), key=lambda x: str(x[0]) if cle_ != "taille" else int(x[0]))}
    for var in VARIANTES:
        orig = defaultdict(lambda: [0, 0])
        for r in resultats:
            if r["squelette juste"] or var.startswith("oracle"):
                for o, (a, b) in r["verdicts"][var]["par origine"].items():
                    orig[o][0] += a
                    orig[o][1] += b
        sortie[f"feuilles par origine ({var}{'' if var.startswith('oracle') else ', trous au squelette juste'})"] = {o: {"feuilles": a, "justes %": pourcent(b, a)} for o, (a, b) in sorted(orig.items(), key=lambda x: -x[1][0])}
    ms = [r["ms"] for r in resultats if r.get("ms")]
    if ms:
        sortie["coût (ms par trou, médiane / p90)"] = {k: [round(float(np.median([m[k] for m in ms])), 1), round(float(np.percentile([m[k] for m in ms], 90)), 1)] for k in ms[0]}
    comptes = [r["comptes"] for r in resultats if r.get("comptes")]
    if comptes:
        sortie["calque (médiane / max)"] = {k: [float(np.median([c[k] for c in comptes])), float(max(c[k] for c in comptes))] for k in ("nœuds", "arêtes", "copies", "membres")}
    sortie["erreurs"] = Counter(r.get("erreur", "").split("(")[0] for r in resultats if r.get("erreur"))
    return sortie


def mesurer(chemin_modele: Path, cote: str, ouvriers: int = 6, nombre: int | None = None, nom: str | None = None, journal=print) -> dict:
    import multiprocessing as mp
    from trous.jeu import JeuDeTrous
    jeu = JeuDeTrous()
    numeros = jeu.selection(cote)
    if nombre:
        numeros = numeros[:nombre]
    parts = [numeros[k::ouvriers].tolist() for k in range(ouvriers)]
    debut = time.perf_counter()
    ctx = mp.get_context("spawn")
    with ctx.Pool(ouvriers) as pool:
        morceaux = pool.map(_ouvrier, [(str(chemin_modele), cote, p, "cpu") for p in parts if p])
    resultats = [r for m in morceaux for r in m]
    resultats.sort(key=lambda r: r["numéro"])
    resume = resumer(resultats)
    resume["secondes"] = round(time.perf_counter() - debut, 1)
    resume["modèle"] = str(chemin_modele)
    resume["côté"] = cote
    MESURES.mkdir(parents=True, exist_ok=True)
    nom = nom or f"trous-graphe.{Path(chemin_modele).stem}.{cote}"
    (MESURES / f"{nom}.json").write_text(json.dumps(resume, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    allege = [{k: v for k, v in r.items() if k != "squelette"} | {"feuilles": [(fe["clé"], fe.get("valeur"), fe.get("voie")) for n in r.get("squelette", []) for fe in n["feuilles"]]}
              for r in resultats]
    (MESURES / f"{nom}.trous.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False, default=str) for r in allege), encoding="utf-8")
    journal(json.dumps({k: v for k, v in resume.items() if k in ("tout", "coût (ms par trou, médiane / p90)", "calque (médiane / max)", "secondes", "erreurs")},
                       ensure_ascii=False, indent=1, default=str))
    return resume


def lire(nom: str, reussis: int = 2, echoues: int = 3, graine: int = 20261101, journal=print) -> None:
    """Imprime des trous joués (depuis `MESURES/<nom>.trous.jsonl`) : le texte à trou, la cible avec les origines, ce que le pilote a écrit
    feuille par feuille et par quelle voie, le verdict — `reussis` trous strictement justes et `echoues` trous faux, tirés au hasard."""
    import random
    from trous.jeu import JeuDeTrous
    lignes = [json.loads(l) for l in (MESURES / f"{nom}.trous.jsonl").read_text(encoding="utf-8").splitlines()]
    hasard = random.Random(graine)
    bons = [r for r in lignes if r["verdicts"]["modèle"]["strict"]]
    mauvais = [r for r in lignes if not r["verdicts"]["modèle"]["strict"] and r["reconstructible"]]
    hasard.shuffle(bons)
    hasard.shuffle(mauvais)
    jeu = JeuDeTrous()
    for r in bons[:reussis] + mauvais[:echoues]:
        t = jeu.lire([r["numéro"]])[0]
        journal(f"\n── {'RÉUSSI' if r['verdicts']['modèle']['strict'] else 'ÉCHOUÉ'} — {t['id']} ({t['chemin']}, {t['fonction']['nom']} l. {t['trou']['ligne']}), "
                f"{t['trou']['sorte']}, taille {t['trou']['taille']}, rôle {t['trou']['rôle']} de {t['trou']['type_parent']}")
        texte = t["texte_avec_trou"]
        pos = texte.find(t["marque"])
        debut = texte.rfind("\n", 0, max(0, pos - 160)) + 1
        fin = texte.find("\n", pos + 160)
        journal(texte[debut:fin if fin > 0 else None])
        journal(f"   supprimé : {t['texte_supprimé']!r}")
        journal("   cible    : " + " ; ".join(f"{n['type']}@{n['rôle']}" + "".join(f" [{fe['clé']}={fe['valeur']!r} ← {fe['origine']}/{fe.get('sous', '')}]" for fe in n["feuilles"])
                                            for n in t["cible"]))
        journal(f"   squelette juste : {r['squelette juste']} (strict {r['squelette strict']}) ; feuilles écrites : {r.get('feuilles')}")
        v = r["verdicts"]
        journal(f"   verdicts : modèle strict {v['modèle']['strict']} / sans lettre libre {v['modèle']['sans lettre libre']} ; sans copie {v['sans copie']['strict']} ; "
                f"règle {v['règle']['strict']} ; squelette du corrigé : modèle {v['oracle : modèle']['strict']}, sans copie {v['oracle : sans copie']['strict']}, "
                f"règle {v['oracle : règle']['strict']} ; par origine (modèle) {v['modèle']['par origine']}")


def main() -> None:
    p = argparse.ArgumentParser()
    sp = p.add_subparsers(dest="commande")
    m = sp.add_parser("mesurer")
    m.add_argument("--modele", type=Path, required=True)
    m.add_argument("--cote", default="dev")
    m.add_argument("--ouvriers", type=int, default=6)
    m.add_argument("--nombre", type=int, default=None)
    m.add_argument("--nom", default=None)
    l = sp.add_parser("lire")
    l.add_argument("--nom", required=True)
    l.add_argument("--reussis", type=int, default=2)
    l.add_argument("--echoues", type=int, default=3)
    pl = sp.add_parser("plafond")
    pl.add_argument("--cote", default="dev")
    pl.add_argument("--nombre", type=int, default=None)
    a = p.parse_args()
    if a.commande == "lire":
        lire(a.nom, a.reussis, a.echoues)
    elif a.commande == "plafond":
        plafond_des_candidats(a.cote, a.nombre)
    else:
        mesurer(a.modele, a.cote, a.ouvriers, a.nombre, a.nom)



# ═══════════════════════════════ le plafond des candidats (sans réseau) ═══════════════════════════════

def plafond_des_candidats(cote: str = "dev", nombre: int | None = None, journal=print) -> dict:
    """Ce que les candidats permettent, sans réseau, avec le squelette et les feuilles visibles du corrigé : pour chaque feuille, par origine
    fine, (a) un candidat visible porte la valeur (pas 2) ; (b) sinon, un candidat de copie ou un membre la porte (pas 3) ; (c) la règle « premier
    candidat de copie » la donne ; et par trou : toutes les feuilles pointables sont atteignables (« plafond sans lettre libre »), et le témoin
    règle. Écrit `MESURES/trous-graphe.plafond.<cote>.json`."""
    from pilote.code_trous import decisions_de_copie, decisions_des_feuilles, decisions_du_squelette
    monde = Monde()
    v = monde.vocabulaire
    numeros = monde.jeu.selection(cote)
    if nombre:
        numeros = numeros[:nombre]
    par_origine = defaultdict(lambda: Counter())
    trous = Counter()
    par_sorte = defaultdict(Counter)
    t0 = time.perf_counter()
    for debut in range(0, len(numeros), 256):
        for trou in monde.jeu.lire(numeros[debut:debut + 256]):
            trous["trous"] += 1
            sorte = trou["trou"]["sorte"]
            par_sorte[sorte]["trous"] += 1
            calque = CalqueDeTrou(monde, trou)
            sq = squelette_de_la_cible(trou["cible"])
            calque.poser_squelette(sq)
            d2 = decisions_des_feuilles(calque, v, forcer=True)
            visibles = {d["feuille"]: d["corrects"][0] < len(d["candidats"]) - 1 for d in d2}
            copiables, regle_juste = {}, {}
            if any(fe.get("valeur") is None for n in sq for fe in n["feuilles"]):
                calque.ajouter_copies()
                calque.poser_squelette(sq)
                for d in decisions_de_copie(calque, v):
                    copiables[d["feuille"]] = d["corrects"][0] < len(d["candidats"]) - 1
                    premiers = [k for k, _ in calque.candidats_de_copie(*d["feuille"]) if calque.noeuds[k].ligne[0] == 2]
                    regle_juste[d["feuille"]] = bool(premiers) and calque.noeuds[premiers[0]].valeur == d["attendu"]
            tout_ok, regle_ok, irreductible = True, True, False
            for i, n in enumerate(sq):
                for fe in n["feuilles"]:
                    o = origine_fine(fe)
                    c = par_origine[o]
                    c["feuilles"] += 1
                    k = (i, fe["clé"])
                    vis = visibles.get(k, False)
                    cop = copiables.get(k, False)
                    c["visible"] += vis
                    c["copiable ou membre"] += (not vis) and cop
                    c["atteignable"] += vis or cop
                    c["règle juste"] += vis or regle_juste.get(k, False)
                    if o in ORIGINES_POINTEES:
                        tout_ok &= vis or cop
                        regle_ok &= vis or regle_juste.get(k, False)
                    elif o == "irréductible":
                        irreductible = True
            ok = tout_ok and not irreductible
            trous["plafond sans lettre libre"] += ok
            trous["règle sans lettre libre"] += regle_ok and not irreductible
            trous["reconstructibles (borne)"] += trou["reconstructible"]
            par_sorte[sorte]["plafond"] += ok
            par_sorte[sorte]["borne"] += trou["reconstructible"]
    n = trous["trous"]
    sortie = {"trous": n, "plafond sans lettre libre %": pourcent(trous["plafond sans lettre libre"], n),
              "règle (premier candidat) sans lettre libre %": pourcent(trous["règle sans lettre libre"], n),
              "borne P3 %": pourcent(trous["reconstructibles (borne)"], n),
              "par origine": {o: {"feuilles": c["feuilles"], "visible %": pourcent(c["visible"], c["feuilles"]),
                                  "copiable ou membre %": pourcent(c["copiable ou membre"], c["feuilles"]),
                                  "atteignable %": pourcent(c["atteignable"], c["feuilles"]), "règle juste %": pourcent(c["règle juste"], c["feuilles"])}
                              for o, c in sorted(par_origine.items(), key=lambda x: -x[1]["feuilles"])},
              "par sorte": {s: {"trous": c["trous"], "plafond %": pourcent(c["plafond"], c["trous"]), "borne %": pourcent(c["borne"], c["trous"])}
                            for s, c in sorted(par_sorte.items())},
              "secondes": round(time.perf_counter() - t0, 1)}
    MESURES.mkdir(parents=True, exist_ok=True)
    (MESURES / f"trous-graphe.plafond.{cote}.json").write_text(json.dumps(sortie, ensure_ascii=False, indent=1), encoding="utf-8")
    journal(json.dumps(sortie, ensure_ascii=False, indent=1))
    return sortie


if __name__ == "__main__":
    main()
