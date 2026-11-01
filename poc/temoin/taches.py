"""Le témoin texte sur les tâches fabriquées du plan 3 (PLAN-REFLEXION §10–§12, §15) : les mêmes tâches que le pilote, la demande écrite
en anglais par gabarit, le texte d'avant de chaque fichier touché ; le témoin écrit des éditions « lignes d'avant → lignes d'après »
(`editions.py`, la forme du rapport du témoin §0.5), par morceau de 512 jetons, fenêtre de 2 048 jetons.

À quoi ça sert : sur les 100 commits de Cortex, le pilote (takalaya) et le témoin (texte seul) font tous les deux 0. Le pilote réussit
325 des 367 tâches fabriquées du jeu v2 (dev + test, sans les commits ni les variantes à erreur injectée) ; ce module fabrique, pour ces
mêmes tâches, ce qu'un modèle de texte lit et doit écrire, pour savoir si un modèle de texte de même taille fait aussi bien.

Les tâches, avec un cas réel par famille (leurs ids sont ceux de `pilote/code_demonstrations.preparer("v2")`, gel `43544ba`) :
- **paramètre** `paramètre:poc/code_python/convention.py:valeur_en_texte` (N = 7 appelants) : « Add keyword-only parameter `strict`
  (no default) to `valeur_en_texte` and pass `strict=False` at every call. Defined in poc/code_python/convention.py. » ;
  fichiers donnés : `poc/code_python/convention.py`, `poc/tests/test_code_python_differences.py` (le champ `touchés`) ;
- **renommage** `renommage:poc/cortex/marche.py:entree:actifs` : « Rename local variable `actifs` to `actifs_r` in function `entree`
  (poc/cortex/marche.py). » ;
- **remplacement** `remplacement:poc/code_python/modification.py:assertion_de_d1899` : l'enveloppe `assertion_de_d1899_enveloppe` à la
  fin du fichier, chaque appel remplacé ;
- **faute** `faute:poc/ingestion/entites.py:_racines:1152` : le texte d'avant a la faute (`and` → `or` l. 1152) ; la demande nomme le test
  qui échoue ; le texte d'après est le texte d'origine ;
- **nom_mort** `nom_mort:poc/cortex/marche.py:PROFILS` : retirer le nom s'il n'est lu nulle part dans `poc/`, sinon ne rien changer ;
- **ordre** `ordre:poc/code_python/modification.py:essayer` : deux appels passent `index` et `tests` dans le mauvais ordre ; le texte
  d'après est le texte d'origine.

**Le texte d'après** : pour paramètre, renommage, remplacement et nom_mort, le solveur écrit à la main (`reflexion/solveurs.py`,
`recherche.py`) est rejoué dans l'environnement gelé, et chaque fichier touché est rendu par takalaya à travers la version (le même
rendu que le juge du pilote lit) ; pour faute et ordre, le texte d'origine de l'instantané (la faute ou l'échange retiré). Pour une tâche
du jeu, les actions du solveur rejoué sont comparées à celles du jeu (`data/jeux/reflexion-v2/*.jsonl.gz`).

**L'augmentation du train** (le train du jeu : 973 tâches) : d'autres tâches des mêmes fabriques sur les fichiers du train seulement —
paramètre sur toutes les fonctions éligibles (636 au lieu de 320) et, pour chacune, un second nom de paramètre (`verbeux`,
`mode_strict`…) ; renommage sur d'autres variables locales (tirées par hachage) ; remplacement sur toutes les fonctions éligibles ; ordre
par les variantes de `code_demonstrations.variantes_d_ordre` (deux autres appels échangés). Le solveur les résout sans pytest (contrôle
et compilation seulement) ; une tâche que le solveur rate n'entre pas.

Lancement (toujours par `lancer.sh`, au plus 8 ouvriers) :
    cd poc && ./lancer.sh ../.venv/bin/python -m temoin.taches extraire --processus 8
    cd poc && ./lancer.sh ../.venv/bin/python -m temoin.taches jeu
    cd poc && ./lancer.sh --fils-libres ../.venv/bin/python -m temoin.taches entrainer --taille 04m
Sorties : `data/jeux/temoin-taches/taches.jsonl.gz` (une tâche par ligne), `tokeniseur.json`, `train.npz`, `dev.npz`,
`jeu.resume.json` ; modèles `data/modeles/temoin-taches-<taille>.pt`.
"""

from __future__ import annotations

import argparse
import gzip
import json
import math
import pickle
import random
import sys
import time
import zlib
from collections import Counter
from pathlib import Path

import numpy as np

from temoin.editions import CHEMIN_MAX, FENETRE, MESSAGE_MAX, decouper, editions_de_reference, lignes
from temoin.jeu import PETIT_MORCEAU, SPECIAUX, TAILLE_VOCABULAIRE, apprendre_tokeniseur, ecrire, encoder, entree, sortie
from temoin.partage import RACINE_POC

JEUX = RACINE_POC / "data" / "jeux" / "temoin-taches"
CHEMIN_TACHES = JEUX / "taches.jsonl.gz"
CHEMIN_TOKENISEUR = JEUX / "tokeniseur.json"
MODELES = RACINE_POC / "data" / "modeles"
MESURES = RACINE_POC / "data" / "mesures"
JEU_V2 = RACINE_POC / "data" / "jeux" / "reflexion-v2"
FAMILLES = ("paramètre", "renommage", "remplacement", "faute", "nom_mort", "ordre")
MORCEAU_MAX = 512
RENOMMAGES_AUGMENTES = 2500          # variables locales du train en plus (tirées par hachage)
VARIANTES_D_ORDRE = 6                # variantes d'ordre par tâche du train


# ═══════════════════════════════ la demande ═══════════════════════════════

def demande(tache: dict) -> str:
    """La demande en anglais, écrite par gabarit depuis le but de la tâche (la seule chose que le témoin lit en plus des fichiers).

    Exemple : but `{'sorte': 'ajouter_paramètre', 'cible': 19818, 'nom': 'strict', 'valeur': 'False'}` sur `valeur_en_texte` (fichier
    poc/code_python/convention.py) → « Add keyword-only parameter `strict` (no default) to `valeur_en_texte` and pass `strict=False` at
    every call. Defined in poc/code_python/convention.py. »
    Ce qu'elle fait : un gabarit par sorte de but ; les noms viennent du but et de la tâche (fichier, fonction), jamais du texte d'après.
    L'essentiel vient d'abord : la demande est coupée à 64 jetons (`editions.MESSAGE_MAX`) ; un premier gabarit plus bavard l'était
    pour 702 tâches sur 5 099 (387 remplacements sur 387) ; celui-ci l'est pour 226 paramètres (la fin, « Defined in <chemin> »,
    est perdue), 362 remplacements (la fin, « everywhere, imported alongside ») et 3 renommages.
    """
    but, famille = tache["but"], tache["famille"]
    fichier, fonction = tache.get("fichier", ""), tache.get("fonction", "")
    if famille == "paramètre":
        return (f"Add keyword-only parameter `{but['nom']}` (no default) to `{fonction}` and pass `{but['nom']}={but['valeur']}` "
                f"at every call. Defined in {fichier}.")
    if famille == "renommage":
        if tache.get("portée") == "module":
            return f"Rename module variable `{but['ancien']}` to `{but['nouveau']}` everywhere in {fichier}."
        return f"Rename local variable `{but['ancien']}` to `{but['nouveau']}` in function `{fonction}` ({fichier})."
    if famille == "remplacement":
        return (f"Wrap `{but['ancien']}` as `{but['nouveau']}(*args, **kwargs)` at the end of {fichier}; call it instead of "
                f"`{but['ancien']}` everywhere, imported alongside.")
    if famille == "faute":
        return f"The test {but['nom']} fails. Fix the bug in the code it tests, not the test."
    if famille == "nom_mort":
        return f"Remove module name `{but['nom']}` from {fichier} (and its imports) if it is never read in poc/; else change nothing."
    if famille == "ordre":
        return (f"Some calls to `{but['nom']}` pass the arguments for `{but['premier']}` and `{but['second']}` in the wrong "
                f"order. Put them back in the order of the definition.")
    raise ValueError(f"famille sans gabarit : {famille}")


# ═══════════════════════════════ l'extraction (environnement gelé) ═══════════════════════════════

_ETAT: dict = {}


def controle_d_ordre_textuel(controle: dict) -> dict:
    """Le contrôle d'une tâche d'ordre sans le monde modifié : `recherche.preparer_ordre` range les sites par id de nœud de ce monde
    (`sites[id] = [chemin, rang]`) ; ici chaque site prend pour clé son rang dans la liste triée des clés « chemin:rang » de `par_rang`
    (les mêmes appels : `preparer_ordre` lit chaque appel de la fonction dans `par_rang`). `controles.controle_ordre` vérifie alors les
    mêmes appels, aux mêmes positions, avec les mêmes textes attendus.
    Exemple : `par_rang = {"poc/a.py:0": {"positions": [0, 1], "attendus": ["x", "y"]}}` → `sites = {"0": ["poc/a.py", 0]}`."""
    info = dict(controle)
    sites, positions, attendus = {}, {}, {}
    for k, cle in enumerate(sorted(info["par_rang"])):
        chemin, _, rang = cle.rpartition(":")
        sites[str(k)] = [chemin, int(rang)]
        positions[str(k)] = info["par_rang"][cle]["positions"]
        attendus[str(k)] = info["par_rang"][cle]["attendus"]
    info.update(sites=sites, positions=positions, attendus=attendus)
    return info


def fiche(tache: dict, fichiers: list[dict], origine: str, solveur: dict | None) -> dict:
    """La ligne de `taches.jsonl.gz` : ce que lit le témoin (demande, fichiers d'avant), ce qu'il doit écrire (fichiers d'après), et ce
    que le juge du pilote relit (le contrôle, les cibles pytest, la vérité). `fichiers` : [{chemin, avant, après, original}] — `original`
    est le texte de l'instantané (la ligne de base de pytest)."""
    controle = tache.get("contrôle") or {}
    if tache["famille"] == "ordre":
        controle = controle_d_ordre_textuel(controle)
    return {"id": tache["id"], "famille": tache["famille"], "split": tache["split"], "origine": origine, "N": tache.get("N"),
            "fichier": tache.get("fichier"), "fonction": tache.get("fonction"), "portée": tache.get("portée"),
            "but": {k: v for k, v in tache["but"].items() if k not in ("cible", "symbole")}, "demande": demande(tache),
            "contrôle": controle, "cibles_pytest": tache.get("cibles_pytest") or [], "vérité": tache.get("vérité"),
            "site": tache.get("site"), "touchés": tache["touchés"], "fichiers": fichiers, "solveur": solveur}


def extraire_une(tache: dict) -> bytes:
    """Une tâche → sa fiche (pickle compressé). Faute et ordre : les textes, sans environnement. Les autres : le solveur rejoué dans
    l'environnement gelé, chaque fichier touché rendu à travers la version, puis les vérifications de la racine (le juge du pilote)."""
    origine = tache.get("_origine", "jeu")
    textes = _ETAT["index"].textes
    try:
        if tache["famille"] in ("faute", "ordre"):
            fichiers = [{"chemin": c, "avant": tache["textes_modifiés"].get(c, textes[c]), "après": textes[c], "original": textes[c]}
                        for c in tache["touchés"]]
            return zlib.compress(pickle.dumps(fiche(tache, fichiers, origine, None)))
        from pilote.code_demonstrations import monde_de_la_tache
        from reflexion import controles, solveurs
        from reflexion.environnement import Environnement
        monde, preparee, tests = monde_de_la_tache(tache)
        env = Environnement(monde, preparee, lanceur_de_tests=None if origine == "augmentation" else tests)
        rec = solveurs.Enregistreur(env, avec_fenetres=False)
        exception = None
        try:
            solveurs.solveur(tache["famille"])(rec, preparee)
        except Exception as e:  # noqa: BLE001 — compté
            exception = f"{type(e).__name__}: {str(e)[:200]}"
        try:
            juge = controles.verifier(env, env.pile[0], racine=True)
            rendus = {c: env.m.render_source(env.monde.fichiers[c], env.v_code) for c in preparee["touchés"]}
        finally:
            verdict = env.verdict
            env.fermer()
        fichiers = [{"chemin": c, "avant": textes[c], "après": rendus[c], "original": textes[c]} for c in preparee["touchés"]]
        solveur = {"actions": [p["action"] for p in rec.pas], "verdict": verdict, "exception": exception,
                   "juge": [(v["sorte"], v["ok"], v["détail"][:200]) for v in juge],
                   "réussi": bool(juge) and all(v["ok"] for v in juge) and exception is None}
        return zlib.compress(pickle.dumps(fiche(preparee, fichiers, origine, solveur)))
    except Exception as e:  # noqa: BLE001 — la tâche est comptée, écartée
        return zlib.compress(pickle.dumps({"id": tache["id"], "famille": tache["famille"], "split": tache["split"],
                                           "exclue": f"{type(e).__name__}: {str(e)[:300]}"}))


def taches_augmentees(index, taches: list[dict]) -> list[dict]:
    """Les tâches du train ajoutées pour le témoin (voir l'en-tête). Ids préfixés « aug: »."""
    from pilote.code_demonstrations import variantes_d_ordre
    from reflexion.taches import NOMS_DE_PARAMETRE, taches_parametre, taches_remplacement, taches_renommage, tirage
    deja = {t["id"] for t in taches}
    sortie = []
    for t in taches_parametre(index):
        if t["erreur"] is not None or t["split"] != "train":
            continue
        if t["id"] not in deja:
            sortie.append({**t, "id": "aug:" + t["id"]})
        # un second nom de paramètre, absent des fichiers touchés (la règle de la fabrique)
        libres = [p for p in NOMS_DE_PARAMETRE if p != t["but"]["nom"] and all(index.compte_par_fichier[c][p] == 0 for c in t["touchés"])]
        if libres:
            autre = libres[tirage(t["id"] + ":nom", len(libres))]
            sortie.append({**t, "id": f"aug:{t['id']}:{autre}", "but": {**t["but"], "nom": autre},
                           "contrôle": {**t["contrôle"], "nom": autre}})
    locales = [t for t in taches_renommage(index, locales_max=10 ** 6) if t["erreur"] is None and t["split"] == "train" and t["id"] not in deja]
    locales = sorted(locales, key=lambda t: tirage(t["id"] + ":aug", 10 ** 9))[:RENOMMAGES_AUGMENTES]
    sortie += [{**t, "id": "aug:" + t["id"]} for t in locales]
    sortie += [{**t, "id": "aug:" + t["id"]} for t in taches_remplacement(index)
               if t["erreur"] is None and t["split"] == "train" and t["id"] not in deja]
    sortie += [{**t, "id": "aug:" + t["id"]} for t in variantes_d_ordre(index, taches, VARIANTES_D_ORDRE)]
    for t in sortie:
        t["_origine"] = "augmentation"
    return sortie


def actions_du_jeu() -> dict[str, list[str]]:
    """Les actions du solveur enregistrées dans le jeu v2, par id de tâche (sans les variantes à erreur)."""
    sortie = {}
    for split in ("train", "dev", "test"):
        with gzip.open(JEU_V2 / f"{split}.jsonl.gz", "rt", encoding="utf-8") as f:
            for ligne in f:
                t = json.loads(ligne)
                if t.get("erreur") is None and t["famille"] != "commit":
                    sortie[t["id"]] = [p["action"] for p in t["pas"]]
    return sortie


def commande_extraire(arguments) -> None:
    from pilote.code_boucle import executer_avec_delai
    from pilote.code_demonstrations import _ETAT as ETAT_DEMONSTRATIONS
    from pilote.code_demonstrations import preparer
    debut = time.perf_counter()
    taches = [t for t in preparer("v2") if t.get("erreur") is None and t["famille"] != "commit"]
    _ETAT.update(ETAT_DEMONSTRATIONS)
    garde = JEUX / "taches_augmentees.pkl"            # la fabrique des tâches augmentées : 14 min ; gardée
    if not arguments.augmenter:
        augmentees = []
    elif garde.exists():
        augmentees = pickle.loads(garde.read_bytes())
    else:
        augmentees = taches_augmentees(_ETAT["index"], taches)
        JEUX.mkdir(parents=True, exist_ok=True)
        garde.write_bytes(pickle.dumps(augmentees))
    toutes = taches + augmentees
    if arguments.limite:
        toutes = toutes[:: max(1, len(toutes) // arguments.limite)][:arguments.limite]
    print(f"{len(taches)} tâches du jeu, {len(augmentees)} augmentées ; préparation {time.perf_counter() - debut:.0f} s", flush=True)
    enregistrees = actions_du_jeu()
    JEUX.mkdir(parents=True, exist_ok=True)
    bilan = Counter()
    provisoire = CHEMIN_TACHES.with_suffix(".provisoire")
    with gzip.open(provisoire, "wt", encoding="utf-8") as f:
        for k, (tache, brut) in enumerate(executer_avec_delai(toutes, arguments.processus, arguments.delai, extraire_une)):
            if brut is None:
                bilan[f"tuées au délai : {tache['famille']}"] += 1
                continue
            r = pickle.loads(zlib.decompress(brut))
            if r.get("exclue"):
                bilan[f"exclues : {r['famille']}"] += 1
                print("exclue", r["id"], r["exclue"], flush=True)
                continue
            if r["solveur"] is not None:
                if r["origine"] == "jeu" and r["id"] in enregistrees:
                    bilan["actions identiques au jeu"] += r["solveur"]["actions"] == enregistrees[r["id"]]
                    bilan["actions comparées au jeu"] += 1
                bilan[f"solveur réussi : {r['origine']}"] += r["solveur"]["réussi"]
                if r["origine"] == "augmentation" and not r["solveur"]["réussi"]:
                    bilan["augmentées écartées (solveur raté)"] += 1
                    continue
                r["solveur"].pop("actions")
            bilan[f"{r['origine']} {r['split']} {r['famille']}"] += 1
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
            if (k + 1) % 200 == 0:
                print(f"  {k + 1} / {len(toutes)} · {time.perf_counter() - debut:.0f} s", flush=True)
    provisoire.rename(CHEMIN_TACHES)
    resume = {"tâches": dict(sorted(bilan.items())), "secondes": round(time.perf_counter() - debut),
              "instantané": _ETAT["sha"], "gel": "43544ba (code_demonstrations.preparer('v2'))"}
    (JEUX / "taches.resume.json").write_text(json.dumps(resume, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(resume, ensure_ascii=False, indent=1))


def lire_taches(chemin: Path = CHEMIN_TACHES, splits: set[str] | None = None) -> list[dict]:
    """Les tâches extraites ; la demande est réécrite par `demande` à la lecture (le gabarit peut changer sans refaire l'extraction)."""
    with gzip.open(chemin, "rt", encoding="utf-8") as f:
        taches = [t for t in map(json.loads, f) if splits is None or t["split"] in splits]
    for t in taches:
        t["demande"] = demande(t)
    return taches


# ═══════════════════════════════ le jeu ═══════════════════════════════

def charger_tokeniseur(chemin: Path = CHEMIN_TOKENISEUR):
    from tokenizers import Tokenizer
    return Tokenizer.from_file(str(chemin))


def morceaux_du_fichier(tok, avant: str, budget: int = MORCEAU_MAX) -> tuple[list[tuple[int, int]], list[list[int]]]:
    """Les morceaux du texte d'avant et leurs jetons (`temoin.jeu.morceaux_du_fichier`, avec ce tokeniseur)."""
    from temoin.jeu import morceaux_du_fichier as morceaux
    return morceaux(tok, avant, budget)


def noms_de_la_demande(tache: dict) -> set[str]:
    """Les noms que la demande désigne (fonction, paramètre, ancien et nouveau nom, nom à retirer…) : un morceau qui en contient un et
    qu'il ne faut pas toucher est un exemple « difficile » (une autre variable du même nom dans une autre fonction, un appel d'une autre
    fonction homonyme…). Exemple : renommage `actifs` → `actifs_r` dans `entree` → {"actifs", "actifs_r", "entree"}."""
    noms = {tache.get("fonction") or ""}
    noms |= {v for k, v in tache["but"].items() if k in ("nom", "ancien", "nouveau", "premier", "second") and isinstance(v, str)}
    return {n.split(".")[-1].split("::")[-1] for n in noms if n}


def garder_sans_edition(tache: dict, chemin: str, budget: int, k: int, texte: str, part: int) -> bool:
    """Un morceau sans édition entre au jeu s'il contient un nom de la demande (voir `noms_de_la_demande`), sinon une fois sur
    100 / `part` (tirage stable : sha256 de la tâche, du fichier, de la découpe et du rang). Sans ce tri, 97 % des exemples seraient des
    morceaux sans édition (15 251 sur 15 760 sur un échantillon de 119 tâches du train) et une époque lirait ~170 M de jetons."""
    import hashlib
    if any(n in texte for n in noms_de_la_demande(tache)):
        return True
    cle = f"{tache['id']}|{chemin}|{budget}|{k}".encode("utf-8")
    return int(hashlib.sha256(cle).hexdigest()[:8], 16) % 100 < part


def exemples_d_une_tache(tok, tache: dict, budgets=(MORCEAU_MAX, PETIT_MORCEAU), part_sans_edition: int | None = None) -> tuple[list, Counter]:
    """Les exemples d'entraînement d'une tâche : pour chaque fichier touché et chaque découpe, un exemple par morceau (entrée : chemin,
    demande, morceau ; sortie : ses éditions de référence, ou `<fin>` seul). Une découpe dont les éditions de référence ne redonnent pas
    le texte d'après est écartée (comptée), un morceau dont l'entrée et la sortie dépassent la fenêtre aussi. `part_sans_edition` : les
    morceaux sans édition sont triés par `garder_sans_edition` (None : tous gardés)."""
    bilan, exemples, vus = Counter(), [], set()
    for f in tache["fichiers"]:
        lignes_avant = lignes(f["avant"])
        for budget in budgets:
            morceaux, ids = morceaux_du_fichier(tok, f["avant"], budget)
            ref = editions_de_reference(f["avant"], f["après"], morceaux)
            if not ref.exacte:
                bilan["découpes à référence inexacte"] += 1
                continue
            for k, (ids_m, editions) in enumerate(zip(ids, ref.par_morceau)):
                if not editions and part_sans_edition is not None:
                    a, b = morceaux[k]
                    if not garder_sans_edition(tache, f["chemin"], budget, k, "".join(lignes_avant[a:b]), part_sans_edition):
                        bilan["morceaux sans édition écartés"] += 1
                        continue
                e, s = entree(tok, f["chemin"], tache["demande"], ids_m), sortie(tok, editions)
                if len(e) + len(s) > FENETRE:
                    bilan["morceaux à sortie trop longue"] += 1
                    continue
                cle = tuple(e + s)
                if cle in vus:
                    continue
                vus.add(cle)
                exemples.append((e, s))
                bilan["exemples"] += 1
                bilan["exemples sans édition"] += not editions
    return exemples, bilan


def commande_jeu(arguments) -> None:
    debut = time.time()
    taches = lire_taches()
    train = [t for t in taches if t["split"] == "train" and (arguments.avec_augmentation or t["origine"] == "jeu")]
    dev = [t for t in taches if t["split"] == "dev"]
    tok_chemin = Path(arguments.tokeniseur) if arguments.tokeniseur else CHEMIN_TOKENISEUR
    if not tok_chemin.exists():
        # appris sur le train seul (les fichiers d'avant et d'après, les demandes) : aucun fichier du dev ni du test
        apprendre_tokeniseur((x for t in train for x in [t["demande"]] + [g for f in t["fichiers"] for g in (f["chemin"], f["avant"], f["après"])]),
                             tok_chemin, TAILLE_VOCABULAIRE)
    tok = charger_tokeniseur(tok_chemin)
    resume = {"tokeniseur": str(tok_chemin.relative_to(RACINE_POC)), "vocabulaire": TAILLE_VOCABULAIRE,
              "demandes coupées à 64 jetons": sum(len(encoder(tok, t["demande"])) > MESSAGE_MAX for t in taches),
              "chemins coupés à 24 jetons": sum(len(encoder(tok, f["chemin"])) > CHEMIN_MAX for t in taches for f in t["fichiers"]),
              "demande, jetons (max)": max(len(encoder(tok, t["demande"])) for t in taches)}
    suffixe = arguments.suffixe
    for nom, liste in (("train", train), ("dev", dev)):
        exemples, bilan = [], Counter()
        for t in liste:
            e, b = exemples_d_une_tache(tok, t, part_sans_edition=arguments.part_sans_edition)
            exemples += e
            bilan.update(b)
        bilan["tâches"] = len(liste)
        bilan.update(Counter(f"tâches {t['famille']}" for t in liste))
        ecrire(exemples, JEUX / f"{nom}{suffixe}.npz")
        longueurs = [len(e) + len(s) for e, s in exemples]
        resume[nom] = {**dict(bilan), "jetons": int(sum(longueurs)), "jetons de sortie": int(sum(len(s) for _, s in exemples)),
                       "longueur max": max(longueurs)}
    resume["secondes"] = round(time.time() - debut, 1)
    (JEUX / f"jeu{suffixe}.resume.json").write_text(json.dumps(resume, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(resume, ensure_ascii=False, indent=1))


# ═══════════════════════════════ l'entraînement ═══════════════════════════════

def commande_entrainer(arguments) -> None:
    """La boucle de `temoin/entrainer.py` (mêmes lots par longueur, même perte sur les seules éditions, AdamW, échauffement puis
    cosinus, bf16, meilleur dev gardé) sur le jeu des tâches ; le modèle garde le chemin de son tokeniseur."""
    import torch
    from temoin.entrainer import charger_jeu, evaluer, lots_par_longueur, perte_du_lot, tenseurs
    from temoin.reseau import construire, nombre_de_parametres
    torch.manual_seed(arguments.graine)
    appareil = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    if appareil.type == "cuda":
        torch.cuda.set_per_process_memory_fraction(arguments.fraction_carte)
        torch.backends.cuda.matmul.allow_tf32 = True
    suffixe = arguments.suffixe
    train = charger_jeu(JEUX / f"train{suffixe}.npz")
    dev = charger_jeu(JEUX / f"dev{suffixe}.npz")
    lots_train = lots_par_longueur(train, arguments.jetons_par_lot)
    lots_dev = lots_par_longueur(dev, arguments.jetons_par_lot)
    reseau = construire(arguments.taille, TAILLE_VOCABULAIRE).to(appareil)
    parametres = nombre_de_parametres(reseau)
    lr = arguments.lr or {"04m": 3e-3, "2m": 2e-3}.get(arguments.taille, 6e-4)
    decroissants = [p for _, p in reseau.named_parameters() if p.dim() >= 2]
    autres = [p for _, p in reseau.named_parameters() if p.dim() < 2]
    optimiseur = torch.optim.AdamW([{"params": decroissants, "weight_decay": 0.1}, {"params": autres, "weight_decay": 0.0}],
                                   lr=lr, betas=(0.9, 0.95), fused=appareil.type == "cuda")
    pas_total = arguments.epoques * len(lots_train)
    echauffement = min(500, pas_total // 20)

    def taux(pas):
        if pas < echauffement:
            return (pas + 1) / echauffement
        avance = (pas - echauffement) / max(1, pas_total - echauffement)
        return 0.1 + 0.9 * 0.5 * (1 + math.cos(math.pi * min(1.0, avance)))
    planificateur = torch.optim.lr_scheduler.LambdaLR(optimiseur, taux)
    nom = f"temoin-taches-{arguments.taille}{suffixe}{arguments.etiquette}"
    sortie_modele = MODELES / f"{nom}.pt"
    journal_chemin = MESURES / f"{nom}.entrainement.json"
    journal = {"taille": arguments.taille, "paramètres": parametres, "config": reseau.config, "lr": lr,
               "jetons par lot": arguments.jetons_par_lot, "lots par époque": len(lots_train), "exemples train": len(train),
               "exemples dev": len(dev), "époques": []}
    print(json.dumps({k: v for k, v in journal.items() if k != "époques"}, ensure_ascii=False), flush=True)
    debut, meilleur, sans_progres, pas = time.time(), math.inf, 0, 0
    hasard = random.Random(arguments.graine)
    for epoque in range(arguments.epoques):
        ordre = list(range(len(lots_train)))
        hasard.shuffle(ordre)
        somme, n = 0.0, 0
        for k in ordre:
            entrees, cibles, marque = tenseurs(train, lots_train[k], appareil)
            with torch.autocast("cuda", dtype=torch.bfloat16, enabled=appareil.type == "cuda"):
                p, _, m = perte_du_lot(reseau, entrees, cibles, marque)
            (p / m).backward()
            torch.nn.utils.clip_grad_norm_(reseau.parameters(), 1.0)
            optimiseur.step()
            planificateur.step()
            optimiseur.zero_grad(set_to_none=True)
            somme += float(p.detach())
            n += m
            pas += 1
        mesure = evaluer(reseau, dev, lots_dev, appareil)
        ligne = {"époque": epoque + 1, "pas": pas, "perte train": somme / max(1, n), **{f"dev {k}": v for k, v in mesure.items()},
                 "minutes": round((time.time() - debut) / 60, 2)}
        journal["époques"].append(ligne)
        print(json.dumps(ligne, ensure_ascii=False), flush=True)
        if mesure["perte"] < meilleur:
            meilleur, sans_progres = mesure["perte"], 0
            torch.save({"etat": reseau.state_dict(), "config": reseau.config, "taille": arguments.taille, "époque": epoque + 1,
                        "dev": mesure, "tokeniseur": str(CHEMIN_TOKENISEUR)}, sortie_modele)
            journal["meilleure époque"] = epoque + 1
        else:
            sans_progres += 1
        journal_chemin.write_text(json.dumps(journal, ensure_ascii=False, indent=1), encoding="utf-8")
        if sans_progres >= arguments.patience or time.time() - debut > arguments.minutes * 60:
            break
    journal["minutes"] = round((time.time() - debut) / 60, 2)
    journal_chemin.write_text(json.dumps(journal, ensure_ascii=False, indent=1), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="le témoin texte sur les tâches fabriquées du plan 3")
    sous = parser.add_subparsers(dest="commande", required=True)
    p = sous.add_parser("extraire")
    p.add_argument("--processus", type=int, default=8)
    p.add_argument("--delai", type=float, default=900.0)
    p.add_argument("--limite", type=int, default=None)
    p.add_argument("--sans-augmentation", dest="augmenter", action="store_false")
    p = sous.add_parser("jeu")
    p.add_argument("--avec-augmentation", action=argparse.BooleanOptionalAction, default=True)
    p.add_argument("--suffixe", default="")
    p.add_argument("--tokeniseur", default=None)
    p.add_argument("--part-sans-edition", type=int, default=5, help="pour cent des morceaux sans édition ni nom de la demande gardés")
    p = sous.add_parser("entrainer")
    p.add_argument("--taille", required=True)
    p.add_argument("--epoques", type=int, default=40)
    p.add_argument("--minutes", type=float, default=60.0)
    p.add_argument("--lr", type=float, default=None)
    p.add_argument("--jetons-par-lot", type=int, default=32768)
    p.add_argument("--fraction-carte", type=float, default=0.35)
    p.add_argument("--patience", type=int, default=4)
    p.add_argument("--graine", type=int, default=0)
    p.add_argument("--suffixe", default="", help="le jeu `train<suffixe>.npz` (et le nom du modèle)")
    p.add_argument("--etiquette", default="", help="ajoutée au nom du modèle seulement (`-long` : un autre calendrier)")
    arguments = parser.parse_args()
    {"extraire": commande_extraire, "jeu": commande_jeu, "entrainer": commande_entrainer}[arguments.commande](arguments)


if __name__ == "__main__":
    sys.setrecursionlimit(10000)
    main()
