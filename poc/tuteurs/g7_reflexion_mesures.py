"""Le banc des tuteurs G7 (réflexion, diagnostic) : exemples tenus à part et mesures sans réseau.

À quoi ça sert : construire, depuis le jeu `reflexion-v3`, les exemples de chaque cas (contexte réel, attendu connu), mesurer chaque tuteur
et ses variantes par `tuteurs.couverture`, écrire `data/mesures/tuteurs/réflexion-<n>.json`.
Partage : les comptes (`Comptes`) et les cas résolus sont lus sur les tâches du train ; les exemples sont les tâches dev + test (partage de
P4 par fichier : aucun fichier en commun) ; rien de ce qui sert à compter ne sert à mesurer.

Lancement : `cd poc && ../.venv/bin/python -m tuteurs.g7_reflexion_mesures statique` (cas 2, 3, 4, 5, 15, 17 a, 18, 19 sans exécution) ;
`… execution --processus 2` (les lancements pytest : spectre, essais, tests qui séparent, réductions, bissection), puis `… dynamique`.
"""

from __future__ import annotations

import argparse
import math
import pickle
import re
import statistics
import time
from collections import Counter, defaultdict

from tuteurs import Exemple, Option, couverture, ecrire_mesure
from tuteurs import g7_reflexion_diagnostic as G

CACHE_TACHES = G.DOSSIER_G7 / "taches.pkl"
CACHE_CONTEXTES = G.DOSSIER_G7 / "contextes-v2.pkl"


def taches_et_comptes():
    """Les tâches de réparation (train, dev, test) et les comptes du train ; gardées dans `data/tuteurs/g7…/taches.pkl`."""
    G.DOSSIER_G7.mkdir(parents=True, exist_ok=True)
    if CACHE_TACHES.exists():
        taches = pickle.loads(CACHE_TACHES.read_bytes())
    else:
        taches = G.charger_taches(("réparation", "faute"))
        CACHE_TACHES.write_bytes(pickle.dumps(taches))
    reparations = [t for t in taches if t["famille"] == "réparation"]
    comptes = G.Comptes([t for t in reparations if t["split"] == "train"])
    return taches, comptes


def contextes_dev_test(taches, comptes) -> list[dict]:
    """Les contextes des réparations dev + test (gardés sans les comptes) ; le contexte porte `attendue` (la Correction juste)."""
    if CACHE_CONTEXTES.exists():
        ctxs = pickle.loads(CACHE_CONTEXTES.read_bytes())
    else:
        ctxs = []
        for t in taches:
            if t["famille"] != "réparation" or t["split"] == "train":
                continue
            c = G.contexte_de_reparation(t, comptes)
            c.pop("comptes")
            c["attendue"] = G.correction_attendue(t)
            c["sorte"] = t["mutation"]["sorte"]
            c["split"] = t["split"]
            ctxs.append(c)
        CACHE_CONTEXTES.write_bytes(pickle.dumps(ctxs))
    for c in ctxs:
        c["comptes"] = comptes
    return ctxs


def mesurer(tuteur, exemples, egal=None, ks=(1, 2, 3, 5, 20)) -> dict:
    return couverture(tuteur, exemples, ks=ks, egal=egal)


def avec(contexte: dict, **plus) -> dict:
    return {**contexte, **plus}


def par_sorte(tuteur, exemples, cle="sorte", egal=None) -> dict:
    groupes = defaultdict(list)
    for e in exemples:
        groupes[e.contexte[cle]].append(e)
    return {s: {"n": len(v), **{f"@{k}": round(x, 3) for k, x in mesurer(tuteur, v, egal, ks=(1, 5)) ["couverture"].items()}}
            for s, v in sorted(groupes.items())}


def resume(m: dict) -> str:
    c = m["couverture"]
    return (" ".join(f"@{k} {100 * v:.1f}" for k, v in c.items()) + f" | présent {100 * m['présent dans la liste']:.1f} | taille méd "
            f"{m['taille_liste']['médiane']} | vide {100 * m['liste_vide']:.1f} | n {m['exemples']}")


# ═══════════════════════════════ les mesures statiques ═══════════════════════════════

def cas_3(ctxs) -> dict:
    """Cas 3 : rang de la bonne sorte de mutation (6 sortes)."""
    exemples = [Exemple(c, c["sorte"], c["id"]) for c in ctxs]
    sortie = {}
    for v in ("prior", "exception", "complet", "complet_sans_filtre"):
        sortie[v] = mesurer(lambda x, v=v: G.tuteur_sorte_par_signature(avec(x, variante=v)), exemples)
    sortie["témoin uniforme (6 sortes, ordre fixe)"] = mesurer(lambda x: [Option(s, 1.0, "schéma") for s in G.SORTES], exemples)
    sortie["par sorte (complet)"] = par_sorte(G.tuteur_sorte_par_signature, exemples)
    return sortie


def cas_2(ctxs, bonus: dict | None = None) -> dict:
    """Cas 2 : rang de la ligne mutée parmi les lignes de la fonction qui portent un site."""
    exemples = [Exemple(c, c["attendue"].ligne, c["id"]) for c in ctxs]
    sortie = {
        "témoin ordre du texte": mesurer(G.tuteur_lieu_ordre_du_texte, exemples),
        "témoin ordre de la trace": mesurer(G.tuteur_lieu_ordre_de_la_trace, exemples),
        "signature seule": mesurer(G.tuteur_lieu_signature_seule, exemples),
        "trace + valeurs sans signature": mesurer(G.tuteur_lieu_sans_signature, exemples),
        "complet (signature + trace + valeurs)": mesurer(G.tuteur_lieu, exemples),
    }
    sortie["par sorte (complet)"] = par_sorte(G.tuteur_lieu, exemples)
    sortie["par sorte (témoin trace)"] = par_sorte(G.tuteur_lieu_ordre_de_la_trace, exemples)
    return sortie


def cas_corrections(ctxs) -> dict:
    """La liste fermée des corrections (base des cas 4, 5, 15) : rang de la correction exacte."""
    exemples = [Exemple(c, c["attendue"], c["id"]) for c in ctxs]
    import random
    def temoin(x):
        h = list(x["hypotheses"])
        random.Random(x["id"]).shuffle(h)
        n = len(h)
        return [Option(c, (n - i) / n, "schéma") for i, c in enumerate(h)]
    return {"témoin (toutes les hypothèses, ordre tiré)": mesurer(temoin, exemples, ks=(1, 5, 20, 100)),
            "complet": mesurer(G.tuteur_corrections, exemples, ks=(1, 5, 20, 100)),
            "par sorte (complet)": par_sorte(G.tuteur_corrections, exemples)}


def cas_5_18(ctxs, comptes) -> dict:
    """Cas 5 (le cas résolu qui ressemble) et 18 (l'analogie lointaine : cas résolus d'un autre paquet de poc/ seulement)."""
    sortie = {}
    ex_classe = [Exemple(c, G.classe_de(c["attendue"]), c["id"]) for c in ctxs]
    ex_corr = [Exemple(c, c["attendue"], c["id"]) for c in ctxs]
    par_paquet = defaultdict(list)
    for cas in comptes.cas:
        par_paquet[G.paquet_de(cas["fichier"])].append(cas)

    def lointain(x):
        p = G.paquet_de(x["fichier"])
        return [cas for k, v in par_paquet.items() if k != p for cas in v]

    def proche(x):
        return par_paquet.get(G.paquet_de(x["fichier"]), [])
    sortie["5 classe — témoin fréquence globale"] = mesurer(lambda x: G.tuteur_cas_resolu_classe(avec(x, variante="frequence")), ex_classe)
    sortie["5 classe — k plus proches (tout le train)"] = mesurer(G.tuteur_cas_resolu_classe, ex_classe)
    sortie["18 classe — k plus proches, autre paquet seulement"] = mesurer(lambda x: G.tuteur_cas_resolu_classe(avec(x, pool=lointain(x))), ex_classe)
    sortie["18 classe — k plus proches, même paquet seulement"] = mesurer(lambda x: G.tuteur_cas_resolu_classe(avec(x, pool=proche(x))), ex_classe)
    sortie["5 correction — k plus proches"] = mesurer(G.tuteur_cas_resolu, ex_corr, ks=(1, 5, 20, 100))
    sortie["18 correction — autre paquet"] = mesurer(lambda x: G.tuteur_cas_resolu(avec(x, pool=lointain(x))), ex_corr, ks=(1, 5, 20, 100))
    sortie["(rappel) correction — comptes par signature (cas 2-3)"] = mesurer(G.tuteur_corrections, ex_corr, ks=(1, 5, 20, 100))
    nb_paquets = Counter(G.paquet_de(c["fichier"]) for c in ctxs)
    sortie["paquets des exemples"] = dict(nb_paquets)
    return sortie


def cas_18_demarche(taches, comptes) -> dict:
    """Cas 18 (démarche) : la démarche du solveur proposée par les cas d'un autre paquet ; et d'une autre famille (faute → réparation)."""
    reps = [t for t in taches if t["famille"] == "réparation" and t["split"] != "train"]
    par_paquet = defaultdict(list)
    for cas in comptes.cas:
        par_paquet[G.paquet_de(cas["fichier"])].append(cas)
    exemples = []
    for t in reps:
        ctx = {"signature": G.signature_d_erreur(t), "comptes": comptes, "fichier": t["fichier"]}
        exemples.append(Exemple(ctx, G.demarche_de(t["actions"]), t["id"]))

    def lointain(x):
        p = G.paquet_de(x["fichier"])
        return [cas for k, v in par_paquet.items() if k != p for cas in v]
    freq = Counter(c["demarche"] for c in comptes.cas)
    n = sum(freq.values())
    sortie = {"témoin fréquence globale": mesurer(lambda x: [Option(d, v / n, "historique") for d, v in freq.most_common()], exemples),
              "k plus proches, tout le train": mesurer(G.tuteur_demarche_analogue, exemples),
              "k plus proches, autre paquet": mesurer(lambda x: G.tuteur_demarche_analogue(avec(x, pool=lointain(x))), exemples),
              "démarches distinctes au train": len(freq)}
    return sortie


def cas_4_simulation(ctxs, K=(1, 2, 3, 5)) -> dict:
    """Cas 4 simulé : l'agent essaie la première option ; un essai raté est un fait ; l'essai suivant est la première de la liste filtrée.
    Mesure : réussite en au plus K essais, par variante (« aucun » = sans mémoire)."""
    sortie = {}
    for variante in ("aucun", "exact", "site"):
        reussi = Counter()
        identiques = 0
        for c in ctxs:
            options = G.tuteur_corrections(c)
            rates = []
            for essai in range(1, max(K) + 1):
                liste = G.tuteur_sans_les_essais_rates(avec(c, options_de_depart=options, essais_rates=rates, variante=variante))
                if not liste:
                    break
                choix = liste[0].valeur
                if choix in rates:
                    identiques += 1
                if choix == c["attendue"]:
                    for k in K:
                        if essai <= k:
                            reussi[k] += 1
                    break
                rates.append(choix)
        sortie[variante] = {f"réussi en ≤ {k} essais": round(reussi[k] / len(ctxs), 3) for k in K}
        sortie[variante]["essais identiques à un essai raté"] = identiques
    return sortie


def cas_15_simulation(ctxs) -> dict:
    """Cas 15 simulé : la correction choisie (1ʳᵉ) et son contraire ; part où la juste est l'une des deux, part où le contraire est juste
    quand le choix est faux."""
    sortie = {}
    for variante in ("suivante", "autre_site", "autre_sorte"):
        dans, rattrape, faux = 0, 0, 0
        for c in ctxs:
            options = G.tuteur_corrections(c)
            paire = G.tuteur_avocat_du_contraire(avec(c, options_de_depart=options, variante=variante))
            valeurs = [o.valeur for o in paire]
            if c["attendue"] in valeurs:
                dans += 1
            if valeurs and valeurs[0] != c["attendue"]:
                faux += 1
                if len(valeurs) > 1 and valeurs[1] == c["attendue"]:
                    rattrape += 1
        sortie[variante] = {"juste parmi choix + contraire": round(dans / len(ctxs), 3), "choix faux": faux,
                            "contraire juste quand le choix est faux": rattrape,
                            "part rattrapée": round(rattrape / max(1, faux), 3)}
    return sortie


TRAJECTOIRES_PILOTE = {
    "P5 g04m plafond": "pilote.essais-g04m.essais.dev-test.trajectoires.pkl",
    "P5 g04m aucun": "pilote.essais-g04m-aucun.essais.dev-test.trajectoires.pkl",
    "P5 g2m plafond": "pilote.essais-g2m.essais.dev-test.trajectoires.pkl",
    "F3 g04m": "pilote.v3graphe-g04m.boucle.dev-test.trajectoires.pkl",
    "F3 g2m": "pilote.v3graphe-g2m.boucle.dev-test.trajectoires.pkl",
}


def essais_du_pilote(trajectoire: list[dict]) -> list[tuple[str, ...]]:
    """Les essais d'une trajectoire du pilote : chaque suite d'opérations `<op> … </op>` close par un `lancer_tests`, les `$k` effacés.

    Exemple : [« <op> copier $ #210995 opérateurs#1="==" </op> », « <op> remplacer #210995 $ </op> »] pour un essai."""
    essais, courant = [], []
    for p in trajectoire:
        a = p["action"]
        if a.startswith("<op>"):
            courant.append(re.sub(r"\$\d+", "$", a))
        elif a.startswith("lancer_tests") and courant:
            essais.append(tuple(courant))
            courant = []
        elif a.startswith("rembobiner"):
            courant = []
    return essais


def site_de_l_essai(essai: tuple[str, ...]) -> int | None:
    """Le nœud que vise la première opération d'un essai (« copier $ #210995 … » → 210995)."""
    for op in essai:
        x = re.search(r"<op> (?:copier|renommer|remplacer) (?:\$ )?#(\d+)", op)
        if x:
            return int(x.group(1))
    return None


def cas_4_pilote(taches) -> dict:
    """Cas 4 sur les vraies trajectoires du pilote (P5, F3, dev + test, réparation) : combien d'essais refont un essai déjà raté — ce que
    le tuteur « sans les essais ratés » retire de la liste — et où sont les essais ratés (au site muté ou ailleurs)."""
    verite = {t["id"]: t.get("vérité", {}).get("site") for t in taches if t["famille"] == "réparation"}
    sortie = {}
    for nom, fichier in TRAJECTOIRES_PILOTE.items():
        chemin = G.RACINE_POC / "data" / "mesures" / fichier
        if not chemin.exists():
            continue
        trajs = [x for x in pickle.loads(chemin.read_bytes()) if x.get("famille") == "réparation"]
        c = Counter()
        for x in trajs:
            essais = essais_du_pilote(x["trajectoire"])
            c["tâches"] += 1
            c["essais"] += len(essais)
            if len(essais) >= 2:
                c["tâches à ≥ 2 essais"] += 1
                if essais[1] == essais[0]:
                    c["second essai identique au premier"] += 1
            vus = set()
            repete = False
            for i, e in enumerate(essais):
                dernier = i == len(essais) - 1 and x.get("réussie")
                if e in vus:
                    c["essais qui refont un essai raté"] += 1
                    repete = True
                if not dernier and e not in vus:
                    vus.add(e)
                    s = site_de_l_essai(e)
                    c["essais ratés distincts au site muté" if s == verite.get(x["id"]) else "essais ratés distincts ailleurs"] += 1
            if repete:
                c["tâches avec au moins une répétition"] += 1
                if not x.get("réussie"):
                    c["dont échouées"] += 1
            if x.get("réussie"):
                c["réussies"] += 1
        sortie[nom] = dict(c)
    return sortie


def cas_17a(ctxs) -> dict:
    exemples = [Exemple(c, c["attendue"].ligne, c["id"]) for c in ctxs]
    return {"témoin ordre du texte": mesurer(G.tuteur_lieu_ordre_du_texte, exemples),
            "intention seule": mesurer(G.tuteur_intention_du_test, exemples),
            "cas 2 complet (rappel)": mesurer(G.tuteur_lieu, exemples),
            "cas 2 × intention": mesurer(lambda x: G.tuteur_intention_du_test(avec(x, variante="combine")), exemples)}


def cas_19(ctxs) -> dict:
    avec_comp = [c for c in ctxs if c["trace"] and c["trace"][0].get("comparaison")]
    exemples = [Exemple(c, c["attendue"].ligne, c["id"]) for c in avec_comp]
    return {"exemples avec comparaison": len(avec_comp),
            "témoin ordre de la trace": mesurer(G.tuteur_lieu_ordre_de_la_trace, exemples),
            "à rebours seul": mesurer(lambda x: G.tuteur_a_rebours(avec(x, variante="seul")), exemples),
            "cas 2 complet (rappel)": mesurer(G.tuteur_lieu, exemples),
            "cas 2 × à rebours": mesurer(G.tuteur_a_rebours, exemples),
            "par sorte (cas 2 × à rebours)": par_sorte(G.tuteur_a_rebours, exemples),
            "par sorte (cas 2)": par_sorte(G.tuteur_lieu, exemples)}


def statique():
    t0 = time.time()
    taches, comptes = taches_et_comptes()
    ctxs = contextes_dev_test(taches, comptes)
    print(f"{len(ctxs)} contextes ({time.time() - t0:.0f} s)", flush=True)
    resultats = {}
    for nom, f in (("3", lambda: cas_3(ctxs)), ("2", lambda: cas_2(ctxs)), ("corrections", lambda: cas_corrections(ctxs)),
                   ("5-18", lambda: cas_5_18(ctxs, comptes)), ("18-démarche", lambda: cas_18_demarche(taches, comptes)),
                   ("4-sim", lambda: cas_4_simulation(ctxs)), ("15-sim", lambda: cas_15_simulation(ctxs)),
                   ("17a", lambda: cas_17a(ctxs)), ("19", lambda: cas_19(ctxs))):
        resultats[nom] = f()
        print(f"── {nom} ({time.time() - t0:.0f} s)")
        for k, v in resultats[nom].items():
            print(f"  {k}: {resume(v) if isinstance(v, dict) and 'couverture' in v else v}")
    (G.DOSSIER_G7 / "statique.pkl").write_bytes(pickle.dumps(resultats))
    return resultats


# ═══════════════════════════════ les mesures dynamiques (après les lancements) ═══════════════════════════════

def resultat_du_spectre(t: dict, texte: str | None = None) -> dict | None:
    """Le lancement du texte fautif d'une tâche (gardé ; rien s'il n'a pas été fait)."""
    from tuteurs.g7_reflexion_execution import CACHE, VERSION, empreinte
    import gzip, json
    texte = texte or G.texte_fautif(t)
    if t["famille"] == "réparation":
        d = G.definition_de_la_fonction(texte, t["fonction"], t["mutation"]["ligne"])
        cle = empreinte(sorted({t["fichier"]: texte}.items()), t["cibles_pytest"], t["fichier"], [d.lineno, d.end_lineno], VERSION)
    else:
        cle = empreinte(sorted({t["fichier"]: texte}.items()), t["cibles_pytest"], "", [0, 0], VERSION)
    chemin = CACHE / cle[:2] / f"{cle}.json.gz"
    if not chemin.exists():
        return None
    with gzip.open(chemin, "rt", encoding="utf-8") as f:
        return json.load(f)


def resultat_garde(textes: dict, cibles: list[str]) -> dict | None:
    from tuteurs.g7_reflexion_execution import CACHE, VERSION, empreinte
    import gzip, json
    cle = empreinte(sorted(textes.items()), cibles, "", [0, 0], VERSION)
    chemin = CACHE / cle[:2] / f"{cle}.json.gz"
    if not chemin.exists():
        return None
    with gzip.open(chemin, "rt", encoding="utf-8") as f:
        return json.load(f)


def ochiai_des_lignes(r: dict, fichier: str) -> dict[int, float]:
    """Ochiai par ligne d'un fichier : rouges qui l'exécutent / √(rouges × tous ceux qui l'exécutent)."""
    rel = fichier.removeprefix("poc/")
    f_tot = sum(1 for d in r["tests"].values() if d["issue"] == "failed")
    rouges, verts = Counter(), Counter()
    for d in r["tests"].values():
        if d["issue"] == "skipped":
            continue
        for l in d["lignes"].get(rel, ()):
            (rouges if d["issue"] == "failed" else verts)[l] += 1
    return {l: rouges[l] / math.sqrt(max(1, f_tot) * (rouges[l] + verts[l])) for l in set(rouges) | set(verts)}


def completer_par_l_execution(c: dict, r: dict) -> dict:
    """Ajoute au contexte ce que le lancement du texte fautif a vu : spectre des lignes, appels rouges / verts de la fonction, première
    ligne où la valeur obtenue apparaît, couverture par test des lignes de la fonction, tests rouges."""
    rel = c["fichier"].removeprefix("poc/")
    ochiai = ochiai_des_lignes(r, c["fichier"])
    c = dict(c)
    c["ochiai"] = {l: ochiai.get(l, 0.0) for l in c["lignes"]}
    c["appels_rouges"] = [set(a["lignes"]) for d in r["tests"].values() if d["issue"] == "failed" for a in d["appels"]]
    c["appels_verts"] = [set(a["lignes"]) for d in r["tests"].values() if d["issue"] == "passed" for a in d["appels"]]
    c["couverture"] = {t: sorted(set(d["lignes"].get(rel, ())) & set(c["lignes"])) for t, d in r["tests"].items()}
    c["rouges"] = sorted(t for t, d in r["tests"].items() if d["issue"] == "failed")
    c["tests"] = list(r["tests"])
    comp = (c["trace"][0].get("comparaison") if c["trace"] else None) or {}
    obtenu = comp.get("gauche")
    c["premiere_ligne_de_la_valeur"] = None
    c["lignes_de_l_appel_fautif"] = None
    if obtenu and c["test"] in r["tests"]:
        n = min(len(obtenu), 59)
        appels = [a for a in r["tests"][c["test"]]["appels"] if (a.get("retour") or "")[:n].rstrip("…") == obtenu[:n].rstrip("…")]
        if appels:
            c["lignes_de_l_appel_fautif"] = sorted({l for a in appels for l in a["lignes"]})
    if obtenu and c["test"] in r["tests"]:
        ev = r["tests"][c["test"]]["evenements"]
        n = min(len(obtenu), 59)
        for i, (ligne, changees) in enumerate(ev):
            if i > 0 and any(v[:n].rstrip("…") == obtenu[:n].rstrip("…") for v in changees.values()):
                c["premiere_ligne_de_la_valeur"] = ev[i - 1][0]
                break
    return c


def cas_dynamiques(taches, comptes) -> dict:
    """Cas 2 (spectre), 2 bis (fonction, tâches faute), 17 b (appelants), 19 (valeur observée), sur les lancements faits."""
    ctxs = contextes_dev_test(taches, comptes)
    par_id = {t["id"]: t for t in taches}
    vus = []
    for c in ctxs:
        r = resultat_du_spectre(par_id[c["id"]], c["texte"])
        if r is not None and r["tests"]:
            vus.append(completer_par_l_execution(c, r))
    print(f"{len(vus)} réparations lancées sur {len(ctxs)}", flush=True)
    sortie = {"réparations lancées": len(vus), "réparations dev + test": len(ctxs)}
    ex = [Exemple(c, c["attendue"].ligne, c["id"]) for c in vus]
    rouge_vu = [e for e in ex if e.contexte["rouges"]]
    sortie["lancements où un test est rouge"] = len(rouge_vu)

    def spectre_seul(x):
        n = len(x["lignes"])
        return sorted((Option(l, x["ochiai"][l] + (n - i) / n * 1e-3, "exécution") for i, l in enumerate(x["lignes"])), key=lambda o: -o.score)

    def combine(x, poids=1.0, plancher=0.05):
        return G.tuteur_lieu(avec(x, bonus_de_ligne={l: plancher + poids * v for l, v in x["ochiai"].items()}))
    sortie["2 — témoin ordre de la trace"] = mesurer(G.tuteur_lieu_ordre_de_la_trace, rouge_vu)
    sortie["2 — complet statique (rappel)"] = mesurer(G.tuteur_lieu, rouge_vu)
    sortie["2 — spectre seul (Ochiai)"] = mesurer(spectre_seul, rouge_vu)
    sortie["2 — complet × spectre (plancher 0,05)"] = mesurer(combine, rouge_vu)
    sortie["2 — complet × spectre (plancher 0,3)"] = mesurer(lambda x: combine(x, plancher=0.3), rouge_vu)
    sortie["2 — par sorte (complet × spectre)"] = par_sorte(combine, rouge_vu)
    sortie["17b — appelants seuls"] = mesurer(lambda x: G.tuteur_appelants(avec(x, variante="seul")), rouge_vu)
    sortie["17b — cas 2 × appelants"] = mesurer(G.tuteur_appelants, rouge_vu)
    avec_appels = [e for e in rouge_vu if e.contexte["appels_rouges"]]
    sortie["17b — exemples où la fonction est appelée par un test rouge"] = len(avec_appels)
    sortie["17b — cas 2 (rappel, ces exemples)"] = mesurer(G.tuteur_lieu, avec_appels)
    sortie["17b — cas 2 × appelants (ces exemples)"] = mesurer(G.tuteur_appelants, avec_appels)
    comp = [e for e in rouge_vu if e.contexte["trace"] and e.contexte["trace"][0].get("comparaison")]
    trouvee = [e for e in comp if e.contexte["premiere_ligne_de_la_valeur"]]
    sortie["19 — exemples avec comparaison / valeur obtenue retrouvée"] = [len(comp), len(trouvee)]
    sortie["19 — cas 2 (rappel)"] = mesurer(G.tuteur_lieu, comp)
    sortie["19 — à rebours statique × cas 2"] = mesurer(
        lambda x: G.tuteur_a_rebours(avec(x, premiere_ligne_de_la_valeur=None, lignes_de_l_appel_fautif=None)), comp)
    spec = lambda x: {l: 0.05 + v for l, v in x["ochiai"].items()}
    appel = [e for e in comp if e.contexte["lignes_de_l_appel_fautif"]]
    sortie["19 — exemples où l'appel qui rend la valeur obtenue est retrouvé"] = len(appel)
    sortie["19 — (ces exemples) cas 2 × spectre"] = mesurer(lambda x: G.tuteur_lieu(avec(x, bonus_de_ligne=spec(x))), appel)
    sortie["19 — (ces exemples) appel fautif × cas 2 × spectre"] = mesurer(
        lambda x: G.tuteur_a_rebours(avec(x, bonus_de_ligne=spec(x), premiere_ligne_de_la_valeur=None)), appel)
    sortie["19 — (ces exemples) appel fautif seul"] = mesurer(
        lambda x: G.tuteur_a_rebours(avec(x, variante="seul", premiere_ligne_de_la_valeur=None)), appel)
    sortie["19 — (ces exemples) la ligne mutée est exécutée par l'appel fautif"] = sum(
        e.attendu in e.contexte["lignes_de_l_appel_fautif"] for e in appel)
    sortie["19 — cas 2 × spectre (221)"] = mesurer(lambda x: G.tuteur_lieu(avec(x, bonus_de_ligne=spec(x))), comp)
    sortie["19 — à rebours complet × cas 2 × spectre (221)"] = mesurer(
        lambda x: G.tuteur_a_rebours(avec(x, bonus_de_ligne=spec(x))), comp)
    sortie["17b — appelants × cas 2 × spectre"] = mesurer(lambda x: G.tuteur_appelants(avec(x, bonus_de_ligne=spec(x))), rouge_vu)
    sortie["19 — à rebours valeur observée × cas 2"] = mesurer(lambda x: G.tuteur_a_rebours(avec(x, variante="combine")), comp)
    sortie["19 — à rebours valeur observée seul"] = mesurer(lambda x: G.tuteur_a_rebours(avec(x, variante="seul")), comp)
    sortie["19 — à rebours valeur observée × cas 2 × spectre"] = mesurer(
        lambda x: G.tuteur_a_rebours(avec(x, bonus_de_ligne={l: 0.05 + v for l, v in x["ochiai"].items()})), comp)
    # la liste des corrections, avec le spectre
    exc = [Exemple(e.contexte, e.contexte["attendue"], e.provenance) for e in rouge_vu]
    sortie["corrections — complet statique"] = mesurer(G.tuteur_corrections, exc, ks=(1, 5, 20, 100))
    sortie["corrections — complet × spectre"] = mesurer(
        lambda x: G.tuteur_corrections(avec(x, bonus_de_ligne={l: 0.05 + v for l, v in x["ochiai"].items()})), exc, ks=(1, 5, 20, 100))
    # 2 bis : la fonction fautive, tâches faute
    sortie["2bis"] = cas_2bis(taches)
    return sortie


def issues(r: dict) -> dict[str, str]:
    return {t: d["issue"] for t, d in r["tests"].items() if d["issue"] != "skipped"}


def resultat_d_option(c: dict, o) -> dict | None:
    """Le lancement (gardé) du texte où la correction `o` est faite ; la correction juste = le texte d'origine (lancement commun)."""
    if o == c["attendue"]:
        return resultat_garde({}, c["cibles"])
    texte = G.appliquer(c["texte"], c["definition"], o)
    return resultat_garde({c["fichier"]: texte}, c["cibles"]) if texte is not None else None


def cas_14_4_15(taches, comptes) -> dict:
    """Cas 14 (le test qui sépare les deux premières corrections), 4 (l'erreur après un essai raté a-t-elle changé ?), 15 (le contraire
    vérifié par le test qui départage), sur l'échantillon des variantes lancées."""
    ctxs = contextes_dev_test(taches, comptes)
    par_id = {t["id"]: t for t in taches}
    ex14, ex14t, stats = [], [], Counter()
    res4 = {v: Counter() for v in ("aucun", "exact", "site", "site_si_meme_erreur")}
    res15 = Counter()
    for c in ctxs:
        if not echantillon(c["id"], 40):
            continue
        rm = resultat_du_spectre(par_id[c["id"]], c["texte"])
        if rm is None or not rm["tests"]:
            continue
        c = completer_par_l_execution(c, rm)
        options = G.tuteur_corrections(c)
        runs = {}
        for o in options[:3]:
            r = resultat_d_option(c, o.valeur)
            if r is not None and r["tests"]:
                runs[o.valeur] = r
        if len(runs) < 2 or options[0].valeur not in runs or options[1].valeur not in runs:
            stats["sans lancements"] += 1
            continue
        stats["tâches"] += 1
        a, b = options[0].valeur, options[1].valeur
        ia, ib = issues(runs[a]), issues(runs[b])
        separent = {t for t in set(ia) & set(ib) if ia[t] != ib[t]}
        stats["paires sans test qui sépare"] += not separent
        if separent:
            ctx14 = {**c, "lignes_ab": [a.ligne, b.ligne], "tests": [t for t in c["tests"] if t in ia and t in ib],
                     "appels_directs": {}}
            ex14.append(Exemple(ctx14, separent, c["id"]))
            ex14t.append(Exemple({**ctx14, "variante": "temoin"}, separent, c["id"]))
            stats["tests par tâche"] += len(ctx14["tests"])
        # cas 4 : trois essais au plus, dans l'ordre de la liste, avec les lancements faits
        avant = G_signature(rm)
        for variante in res4:
            rates, inchangee = [], {}
            for essai in range(1, 4):
                liste = G.tuteur_sans_les_essais_rates({**c, "options_de_depart": options, "essais_rates": rates,
                                                        "variante": variante, "erreur_inchangee": inchangee})
                if not liste:
                    break
                choix = liste[0].valeur
                if choix == c["attendue"]:
                    for k in (1, 2, 3):
                        if essai <= k:
                            res4[variante][f"réussi en ≤ {k} essais"] += 1
                    break
                r = runs.get(choix) or resultat_d_option(c, choix)
                if r is None:
                    res4[variante]["essai non lancé"] += 1
                    break
                inchangee[choix] = G_signature(r) == avant
                rates.append(choix)
        # cas 15 : le choix (1ʳᵉ), le contraire (2ᵉ), le fait qui départage = le premier test du cas 14 qui les sépare
        res15["tâches"] += 1
        res15["choix juste"] += a == c["attendue"]
        res15["juste parmi choix + contraire"] += c["attendue"] in (a, b)
        if separent:
            premier = G.tuteur_test_qui_separe({**c, "lignes_ab": [a.ligne, b.ligne],
                                                "tests": [t for t in c["tests"] if t in ia and t in ib]})
            test = premier[0].valeur if premier else None
            if test is not None:
                gagnant = a if ia.get(test) == "passed" and ib.get(test) != "passed" else b if ib.get(test) == "passed" and ia.get(test) != "passed" else a
            else:
                gagnant = a
        else:
            gagnant = a
        res15["juste après le fait qui départage"] += gagnant == c["attendue"]
    n = max(1, stats["tâches"])
    sortie = {"échantillon": dict(stats)}
    sortie["14 — tuteur (couverture, rouges, appel)"] = mesurer(G.tuteur_test_qui_separe, ex14, egal=lambda v, s: v in s, ks=(1, 2, 3, 5))
    sortie["14 — témoin (tous les tests, ordre du fichier)"] = mesurer(G.tuteur_test_qui_separe, ex14t, egal=lambda v, s: v in s, ks=(1, 2, 3, 5))
    sortie["4 — trois essais, lancements réels"] = {v: {k: round(x / n, 3) if not k.startswith("essai non") else x for k, x in cnt.items()}
                                                   for v, cnt in res4.items()}
    sortie["15 — choix / contraire / fait qui départage"] = {k: (round(v / max(1, res15["tâches"]), 3) if k != "tâches" else v)
                                                           for k, v in res15.items()}
    return sortie


def cas_16(taches, n_max: int = 40, processus: int = 2) -> dict:
    """Cas 16 : réduire le test rouge. Pour un échantillon de réparations dont l'assertion qui échoue est dans le corps du test (fonction de
    module, sans paramètres de `parametrize`), chaque réduction proposée (tuteur : top 5 ; témoin par moitiés : top 3) est lancée seule sur
    le texte fautif ; elle est valide si le test échoue encore avec la même exception. La première valide du tuteur est relancée sur le
    texte d'origine : elle doit passer (sinon la réduction a cassé le test, pas trouvé le défaut)."""
    import ast as _ast
    from concurrent.futures import ThreadPoolExecutor
    from tuteurs.g7_reflexion_execution import executer
    choisis = []
    for t in sorted((t for t in taches if t["famille"] == "réparation" and t["split"] != "train"), key=lambda t: G_tirage(t["id"])):
        tr = (t.get("trace") or [None])[0]
        if not tr or not tr.get("point") or "[" in tr["test"]:
            continue
        chemin_test = "poc/" + tr["test"].split("::")[0]
        nom = tr["test"].split("::")[-1]
        if len(tr["test"].split("::")) != 2 or tr["point"]["fichier"] != chemin_test or tr["point"]["fonction"] != nom:
            continue
        texte_test = G.texte_d_origine(chemin_test)
        test = next((n for n in _ast.parse(texte_test).body if isinstance(n, _ast.FunctionDef) and n.name == nom), None)
        if test is None or len(test.body) < 3:
            continue
        cible = next((i for i, s in enumerate(test.body) if s.lineno <= tr["point"]["ligne"] <= s.end_lineno), None)
        if cible is None or cible < 2:
            continue
        choisis.append((t, chemin_test, texte_test, test, tr))
        if len(choisis) >= n_max:
            break
    travaux, par_tache = [], []
    for t, chemin_test, texte_test, test, tr in choisis:
        ctx = {"test_ast": test, "ligne_assert": tr["point"]["ligne"]}
        tut = G.tuteur_reduction(ctx)[:5]
        tem = G.tuteur_reduction({**ctx, "variante": "moities"})[:3]
        fautif = G.texte_fautif(t)
        candidats = {o.valeur for o in tut + tem}
        textes = {k: {t["fichier"]: fautif, chemin_test: G.test_reduit(texte_test, test.name, k)} for k in candidats}
        for k in candidats:
            travaux.append((textes[k], [tr["test"]], "", (0, 0)))
        par_tache.append((t, tr, ctx, tut, tem, textes, chemin_test, texte_test, test))
    with ThreadPoolExecutor(processus) as ex:
        list(ex.map(lambda w: executer(*w), travaux))
    ex_tut, ex_tem, tailles, faux_valides, originaux = [], [], {"tuteur": [], "témoin": []}, 0, 0
    travaux_orig = []
    for t, tr, ctx, tut, tem, textes, chemin_test, texte_test, test in par_tache:
        valides = set()
        for k, tx in textes.items():
            r = executer(tx, [tr["test"]])
            d = r["tests"].get(tr["test"])
            if d and d["issue"] == "failed" and d.get("exception") == tr["exception"]:
                valides.add(k)
        ex_tut.append(Exemple(ctx, valides, t["id"]))
        ex_tem.append(Exemple({**ctx, "variante": "moities"}, valides, t["id"]))
        n = len(test.body)
        for nom, liste in (("tuteur", tut), ("témoin", tem)):
            premiere = next((o.valeur for o in liste if o.valeur in valides), None)
            tailles[nom].append(len(premiere) / n if premiere else None)
        premiere = next((o.valeur for o in tut if o.valeur in valides), None)
        if premiere is not None:
            travaux_orig.append(({chemin_test: G.test_reduit(texte_test, test.name, premiere)}, [tr["test"]], "", (0, 0)))
    with ThreadPoolExecutor(processus) as ex:
        for r, w in zip(ex.map(lambda w: executer(*w), travaux_orig), travaux_orig):
            d = r["tests"].get(w[1][0])
            originaux += 1
            faux_valides += not (d and d["issue"] == "passed")

    def stat(v):
        x = [y for y in v if y is not None]
        return {"trouvée": f"{len(x)}/{len(v)}", "taille gardée (médiane, part des instructions)": round(statistics.median(x), 3) if x else None}
    return {"tâches": len(par_tache),
            "tuteur (tranche arrière d'abord)": mesurer(G.tuteur_reduction, ex_tut, egal=lambda v, s: v in s, ks=(1, 2, 3, 5)),
            "témoin (moitiés)": mesurer(lambda x: G.tuteur_reduction(x), ex_tem, egal=lambda v, s: v in s, ks=(1, 2, 3)),
            "première réduction valide": {k: stat(v) for k, v in tailles.items()},
            "première valide du tuteur relancée sur l'original : échoue aussi (réduction qui casse le test)": f"{faux_valides}/{originaux}"}


def G_tirage(cle: str) -> int:
    import hashlib
    return int(hashlib.sha256(cle.encode("utf-8")).hexdigest()[:8], 16)


def graphe_d_imports() -> dict[str, set[str]]:
    """Les imports de chaque fichier de l'instantané (« poc/x/y.py » → fichiers de `poc/` qu'il importe), par `ast`."""
    import ast as _ast
    racine = G.INSTANTANE / "poc"
    fichiers = {str(p.relative_to(G.INSTANTANE)): p for p in racine.rglob("*.py")}

    def resoudre(module: str) -> str | None:
        base = "poc/" + module.replace(".", "/")
        for c in (base + ".py", base + "/__init__.py"):
            if c in fichiers:
                return c
        return None
    graphe = {}
    for c, p in fichiers.items():
        try:
            arbre = _ast.parse(p.read_text(encoding="utf-8"))
        except SyntaxError:
            continue
        cibles = set()
        for n in _ast.walk(arbre):
            if isinstance(n, _ast.Import):
                for a in n.names:
                    x = resoudre(a.name)
                    if x:
                        cibles.add(x)
            elif isinstance(n, _ast.ImportFrom) and n.module and not n.level:
                x = resoudre(n.module)
                if x:
                    cibles.add(x)
                for a in n.names:
                    y = resoudre(f"{n.module}.{a.name}")
                    if y:
                        cibles.add(y)
        graphe[c] = cibles
    return graphe


def fermeture(graphe: dict[str, set[str]], depart: str) -> set[str]:
    vus, pile = set(), [depart]
    while pile:
        x = pile.pop()
        for y in graphe.get(x, ()):
            if y not in vus:
                vus.add(y)
                pile.append(y)
    return vus


def cas_20(taches, comptes, n_max: int = 30, n_versions: int = 16, processus: int = 2) -> dict:
    """Cas 20 : la bissection dans un historique fabriqué de `n_versions` éditions (15 mutations réelles d'autres fichiers + la mutation de
    la tâche, à une place tirée). La version k = les k premières éditions ; la sonde lance le test rouge de la tâche à la version k.
    Mesure : rang de la coupable (première version qui échoue, trouvée par les sondes) dans la liste du tuteur ; nombre de sondes de la
    bissection classique (témoin), de la bissection pondérée par le tuteur, et de la vérification dans l'ordre du tuteur."""
    from tuteurs.g7_reflexion_execution import executer
    graphe = graphe_d_imports()
    reps = [t for t in taches if t["famille"] == "réparation"]
    cibles = sorted((t for t in reps if t["split"] != "train" and t.get("trace")), key=lambda t: G_tirage("bissection:" + t["id"]))[:n_max]
    resultats, ex_tut, ex_tem = [], [], []
    textes_fautifs: dict[str, str] = {}

    def fautif(t):
        if t["id"] not in textes_fautifs:
            textes_fautifs[t["id"]] = G.texte_fautif(t)
        return textes_fautifs[t["id"]]
    for t in cibles:
        test = t["but"]["nom"]
        fichier_test = "poc/" + test.split("::")[0]
        atteintes = fermeture(graphe, fichier_test)
        autres, fichiers = [], {t["fichier"]}
        for x in sorted(reps, key=lambda x: G_tirage(f"bissection:{t['id']}:{x['id']}")):
            if x["fichier"] not in fichiers:
                autres.append(x)
                fichiers.add(x["fichier"])
            if len(autres) == n_versions - 1:
                break
        j = G_tirage("place:" + t["id"]) % n_versions
        editions = autres[:j] + [t] + autres[j:]
        versions = [{"fichier": e["fichier"], "fonction": e["fonction"], "sorte": e["mutation"]["sorte"]} for e in editions]
        ctx = {"versions": versions, "test": test, "atteintes": atteintes, "p_sorte": comptes.p_sortes(G.signature_d_erreur(t))}
        sondes_faites: dict[int, bool] = {}

        def echoue(k: int) -> bool:
            if k not in sondes_faites:
                textes = {e["fichier"]: fautif(e) for e in editions[:k]}
                r = executer(textes, [test])
                d = r["tests"].get(test)
                sondes_faites[k] = bool(d and d["issue"] == "failed")
            return sondes_faites[k]

        def bissection(ordre_probas: list[float] | None) -> tuple[int, int]:
            a, b, n = 1, n_versions, 0          # les versions 0 (passe) et N (échoue) sont connues : non comptées
            while a < b:
                if ordre_probas is None:
                    m = (a + b) // 2
                else:
                    masse = ordre_probas[a - 1:b]
                    total, cumul, m = sum(masse) or 1.0, 0.0, a
                    for i, p in enumerate(masse):
                        cumul += p
                        if cumul >= total / 2:
                            m = a + i
                            break
                    m = min(max(m, a), b - 1)
                n += 1
                if echoue(m):
                    b = m
                else:
                    a = m + 1
            return a, n
        if not echoue(n_versions) or echoue(0):
            resultats.append({"id": t["id"], "écartée": "le test ne passe pas à la version 0 ou n'échoue pas à la version N"})
            continue
        liste = G.tuteur_bissection(ctx)
        probas = [0.0] * n_versions
        for o in liste:
            probas[o.valeur - 1] = o.score
        coupable_m, sondes_m = bissection(None)
        coupable_p, sondes_p = bissection(probas)
        # vérification dans l'ordre du tuteur : la version k est la coupable ssi k échoue et k − 1 passe
        sondees: set[int] = set()

        def sonde(k: int) -> bool:
            if k not in (0, n_versions):
                sondees.add(k)
            return echoue(k)
        for o in liste:
            k = o.valeur
            if sonde(k) and not sonde(k - 1):
                break
        sondes_l = len(sondees)
        resultats.append({"id": t["id"], "place de la mutation": j + 1, "coupable": coupable_m, "accord": coupable_m == coupable_p,
                          "sondes milieu": sondes_m, "sondes pondérée": sondes_p, "sondes ordre du tuteur": sondes_l,
                          "lancements": len(sondes_faites)})
        ex_tut.append(Exemple(ctx, coupable_m, t["id"]))
        ex_tem.append(Exemple({**ctx, "variante": "milieu"}, coupable_m, t["id"]))
    gardes = [r for r in resultats if "coupable" in r]
    return {"historiques": len(resultats), "gardés": len(gardes),
            "coupable = la mutation de la tâche": sum(1 for r, t in zip(gardes, ex_tut) if r["coupable"] == r["place de la mutation"]),
            "tuteur (rang de la coupable)": mesurer(G.tuteur_bissection, ex_tut, ks=(1, 2, 3, 5)),
            "témoin (ordre de la bissection classique)": mesurer(G.tuteur_bissection, ex_tem, ks=(1, 2, 3, 5)),
            "sondes (moyenne) milieu / pondérée / ordre du tuteur": [
                round(statistics.fmean(r[k] for r in gardes), 2) if gardes else None
                for k in ("sondes milieu", "sondes pondérée", "sondes ordre du tuteur")],
            "accord milieu = pondérée": sum(r["accord"] for r in gardes), "détail": resultats}


def G_signature(r: dict) -> frozenset:
    from tuteurs.g7_reflexion_execution import signature_des_rouges
    return signature_des_rouges(r)


def court_nom(qualifie: str) -> str:
    return qualifie.replace(".<locals>", "").split(".")[-1]


def cas_2bis(taches) -> dict:
    """Cas 2 bis : la fonction fautive parmi celles que le test rouge exécute (tâches faute dev + test)."""
    exemples_t, exemples_s = [], []
    for t in taches:
        if t["famille"] != "faute" or t["split"] == "train":
            continue
        r = resultat_du_spectre(t)
        if r is None or not r["tests"]:
            continue
        rouges = [d for d in r["tests"].values() if d["issue"] == "failed"]
        verts = [d for d in r["tests"].values() if d["issue"] == "passed"]
        spectre = {}
        for f in {f for d in rouges + verts for f in d["fonctions"]}:
            spectre[f] = (sum(1 for d in rouges if f in d["fonctions"]), sum(1 for d in verts if f in d["fonctions"]))
        attendu = f"{t['fichier'].removeprefix('poc/')}::{t['fonction']}"
        ctx = {"spectre_fonctions": spectre, "rouges_total": len(rouges)}
        exemples_t.append(Exemple(ctx, attendu, t["id"]))
        ordre = [m.group(1) for a in t["actions"] for m in [re.search(r"fonction_fautive=(\S+)", a)] if m]
        exemples_s.append(Exemple({"ordre_du_solveur": list(dict.fromkeys(ordre))}, court_nom(t["fonction"]), t["id"]))

    def egal_t(v, attendu):
        return v.split("::")[0] == attendu.split("::")[0] and court_nom(v.split("::")[1]) == court_nom(attendu.split("::")[1])
    tailles = [len(e.contexte["spectre_fonctions"]) for e in exemples_t]
    return {"tâches faute lancées": len(exemples_t),
            "spectre (Ochiai)": mesurer(G.tuteur_fonction_ou_chercher, exemples_t, egal=egal_t, ks=(1, 3, 5, 10, 20)),
            "témoin ordre du solveur (parcours en largeur)": mesurer(G.tuteur_fonction_ordre_du_solveur, exemples_s, ks=(1, 3, 5, 10, 20)),
            "fonctions exécutées par le fichier de tests (médiane)": statistics.median(tailles) if tailles else 0}


# ═══════════════════════════════ l'écriture des mesures au format commun ═══════════════════════════════

def _charger(nom: str) -> dict:
    chemin = G.DOSSIER_G7 / f"{nom}.pkl"
    return pickle.loads(chemin.read_bytes()) if chemin.exists() else {}


def _comme_couverture(n: int, par_k: dict[int, float], taille: float | None = None) -> dict:
    """Une mesure qui n'est pas un rang dans une liste (réussite en k essais, paire choix + contraire) mise au format de `couverture`."""
    return {"exemples": n, "couverture": {str(k): v for k, v in par_k.items()}, "présent dans la liste": max(par_k.values()),
            "taille_liste": {"médiane": taille or 0, "moyenne": taille or 0, "p95": taille or 0}, "liste_vide": 0.0}


def ecrire_tout() -> list:
    """Écrit `data/mesures/tuteurs/réflexion-<n>.json` pour les onze cas du groupe, depuis les mesures gardées."""
    import json
    s, d, red, bis = _charger("statique"), _charger("dynamique"), _charger("reduction"), _charger("bissection")
    pilote = json.loads((G.DOSSIER_G7 / "cas4-pilote.json").read_text()) if (G.DOSSIER_G7 / "cas4-pilote.json").exists() else {}
    jeu = {"jeu": "reflexion-v3, réparations dev + test (674), comptes sur les 1 726 du train ; partage par fichier (P4)"}
    ecrits = []
    if s:
        principal_2 = d.get("2 — complet × spectre (plancher 0,05)") or s["2"]["complet (signature + trace + valeurs)"]
        ecrits.append(ecrire_mesure("réflexion", 2, "où chercher d'abord", principal_2,
                                    {**jeu, "statique": s["2"], "dynamique": {k: v for k, v in d.items() if k.startswith("2")},
                                     "fonction (tâches faute)": d.get("2bis"), "témoin": "ordre de la trace"}))
        ecrits.append(ecrire_mesure("réflexion", 3, "hypothèses selon la signature d'erreur", s["3"]["complet"],
                                    {**jeu, "variantes": s["3"], "témoin": "6 sortes uniformes / fréquence globale"}))
        sim = s["4-sim"]
        n = s["3"]["complet"]["exemples"]
        m4 = _comme_couverture(n, {1: sim["exact"]["réussi en ≤ 1 essais"], 2: sim["exact"]["réussi en ≤ 2 essais"],
                                   3: sim["exact"]["réussi en ≤ 3 essais"], 5: sim["exact"]["réussi en ≤ 5 essais"]},
                               s["corrections"]["complet"]["taille_liste"]["médiane"])
        ecrits.append(ecrire_mesure("réflexion", 4, "ce qui a déjà été essayé", m4,
                                    {**jeu, "lecture": "couverture à k = réussite en au plus k essais quand chaque essai raté sort de la liste",
                                     "simulation": sim, "lancements réels": (d.get("14-4-15") or {}).get("4 — trois essais, lancements réels"),
                                     "trajectoires du pilote": pilote}))
        ecrits.append(ecrire_mesure("réflexion", 5, "le cas résolu qui ressemble", s["5-18"]["5 correction — k plus proches"],
                                    {**jeu, "variantes": s["5-18"], "témoin": "fréquence globale des classes"}))
        sim15 = s["15-sim"]
        dyn15 = (d.get("14-4-15") or {}).get("15 — choix / contraire / fait qui départage", {})
        m15 = _comme_couverture(n, {1: s["corrections"]["complet"]["couverture"]["1"], 2: sim15["suivante"]["juste parmi choix + contraire"]}, 2)
        ecrits.append(ecrire_mesure("réflexion", 15, "l'avocat du contraire", m15,
                                    {**jeu, "lecture": "@1 = le choix seul ; @2 = la juste est le choix ou le contraire", "variantes": sim15,
                                     "vérifié par le test qui départage": dyn15}))
        m17 = d.get("17b — appelants × cas 2 × spectre") or s["17a"]["cas 2 × intention"]
        ecrits.append(ecrire_mesure("réflexion", 17, "changer de point de vue (appelants, intention du test)", m17,
                                    {**jeu, "intention du test": s["17a"], "appelants": {k: v for k, v in d.items() if k.startswith("17b")}}))
        ecrits.append(ecrire_mesure("réflexion", 18, "l'analogie lointaine", s["5-18"]["18 correction — autre paquet"],
                                    {**jeu, "classes": {k: v for k, v in s["5-18"].items() if "18" in k}, "démarche": s["18-démarche"]}))
        m19 = d.get("19 — à rebours complet × cas 2 × spectre (221)") or s["19"]["cas 2 × à rebours"]
        ecrits.append(ecrire_mesure("réflexion", 19, "le raisonnement à rebours", m19,
                                    {**jeu, "statique": s["19"], "dynamique": {k: v for k, v in d.items() if k.startswith("19")}}))
    if d.get("14-4-15"):
        x = d["14-4-15"]
        ecrits.append(ecrire_mesure("réflexion", 14, "l'entrée qui sépare deux hypothèses", x["14 — tuteur (couverture, rouges, appel)"],
                                    {**jeu, "témoin": x["14 — témoin (tous les tests, ordre du fichier)"], "échantillon": x["échantillon"]}))
    if red:
        ecrits.append(ecrire_mesure("réflexion", 16, "réduire le cas qui échoue", red["tuteur (tranche arrière d'abord)"],
                                    {**jeu, **{k: v for k, v in red.items() if k != "tuteur (tranche arrière d'abord)"}}))
    if bis:
        ecrits.append(ecrire_mesure("réflexion", 20, "la bissection dans l'historique", bis["tuteur (rang de la coupable)"],
                                    {**jeu, **{k: v for k, v in bis.items() if k != "tuteur (rang de la coupable)"}}))
    return ecrits


# ═══════════════════════════════ les lancements (exécution) ═══════════════════════════════

def echantillon(identifiant: str, pour_cent: int) -> bool:
    """Un tirage stable par le sha256 de l'id (les échantillons ne dépendent d'aucun hasard)."""
    import hashlib
    return int(hashlib.sha256(identifiant.encode("utf-8")).hexdigest()[:8], 16) % 100 < pour_cent


def travaux_de_spectre(taches) -> list[tuple]:
    """Un lancement par tâche dev + test (réparation et faute) sur le texte fautif, avec la fonction visée tracée (réparation)."""
    travaux = []
    for t in taches:
        if t["split"] == "train":
            continue
        texte = G.texte_fautif(t)
        if t["famille"] == "réparation":
            d = G.definition_de_la_fonction(texte, t["fonction"], t["mutation"]["ligne"])
            travaux.append(({t["fichier"]: texte}, t["cibles_pytest"], t["fichier"], (d.lineno, d.end_lineno)))
        else:
            travaux.append(({t["fichier"]: texte}, t["cibles_pytest"], "", (0, 0)))
    return travaux


def travaux_de_variantes(ctxs, pour_cent: int = 40, rangs: int = 3) -> list[tuple]:
    """Pour un échantillon des réparations : les `rangs` premières corrections du tuteur appliquées au texte fautif, et le texte d'origine
    (une fois par liste de cibles)."""
    travaux, origines = [], set()
    for c in ctxs:
        if not echantillon(c["id"], pour_cent):
            continue
        options = G.tuteur_corrections(c)
        voulues = [o.valeur for o in options[:rangs]]
        for o in options[:rangs]:            # la meilleure autre valeur au même site (ce que « site_si_meme_erreur » propose ensuite)
            autre = next((x.valeur for x in options if (x.valeur.sorte, x.valeur.debut) == (o.valeur.sorte, o.valeur.debut)
                          and x.valeur != o.valeur and x.valeur not in voulues), None)
            if autre is not None:
                voulues.append(autre)
        for v in voulues:
            if v == c["attendue"]:
                continue
            texte = G.appliquer(c["texte"], c["definition"], v)
            if texte is not None:
                travaux.append(({c["fichier"]: texte}, c["cibles"], "", (0, 0)))
        cle = tuple(c["cibles"])
        if cle not in origines:
            origines.add(cle)
            travaux.append(({}, c["cibles"], "", (0, 0)))
    return travaux


def lancer(travaux, processus: int = 2):
    """Lance les travaux dans `processus` fils (chacun attend son pytest) ; affiche l'avancement."""
    from concurrent.futures import ThreadPoolExecutor
    from tuteurs.g7_reflexion_execution import executer
    t0 = time.time()
    faits = 0
    with ThreadPoolExecutor(processus) as ex:
        for r in ex.map(lambda w: executer(*w), travaux):
            faits += 1
            if faits % 20 == 0 or faits == len(travaux):
                print(f"{faits}/{len(travaux)} ({time.time() - t0:.0f} s) {r['fin'][:60]}", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("quoi", choices=["statique", "spectre", "variantes", "dynamique", "reduction", "bissection", "ecrire"])
    p.add_argument("--processus", type=int, default=2)
    a = p.parse_args()
    if a.quoi == "statique":
        statique()
    elif a.quoi == "ecrire":
        for c in ecrire_tout():
            print(c)
    elif a.quoi in ("dynamique", "reduction", "bissection"):
        import json
        taches, comptes = taches_et_comptes()
        f = {"dynamique": lambda: {**cas_dynamiques(taches, comptes), "14-4-15": cas_14_4_15(taches, comptes)},
             "reduction": lambda: cas_16(taches, processus=a.processus),
             "bissection": lambda: cas_20(taches, comptes, processus=a.processus)}[a.quoi]
        r = f()
        (G.DOSSIER_G7 / f"{a.quoi}.pkl").write_bytes(pickle.dumps(r))
        for k, v in r.items():
            if isinstance(v, dict) and "couverture" in v:
                print(f"  {k}: {resume(v)}")
            elif k != "détail":
                print(f"  {k}: {json.dumps(v, ensure_ascii=False, default=str)[:600]}")
    elif a.quoi == "spectre":
        taches, comptes = taches_et_comptes()
        lancer(travaux_de_spectre(taches), a.processus)
    elif a.quoi == "variantes":
        taches, comptes = taches_et_comptes()
        lancer(travaux_de_variantes(contextes_dev_test(taches, comptes)), a.processus)
