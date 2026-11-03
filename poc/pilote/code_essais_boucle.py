"""La boucle fermée du pilote à essais (P5) : la réparation avec une borne d'essais, et K versions par tâche (PLAN-INTELLIGENCE §2.4 a).

Lancement : `cd poc && ../poc/lancer.sh ../.venv/bin/python -m pilote.code_essais_boucle --modele data/modeles/pilote-essais-g04m.pt
--splits dev,test --processus 6 --familles réparation --essais-max 2`

À quoi ça sert : `code_boucle` joue le pilote seul dans l'environnement réel ; ici le pilote est celui de `code_essais` (`PiloteEssais` : l'état
et le constructeur du trait `notes_pointables`), avec :
- `--essais-max K` : au-delà de K essais ratés (un `lancer_tests` en échec après une écriture), seules `rembobiner` et `rendre` restent — la
  mesure « réparation avec 1, 2, 3 essais » ; sans l'option, la politique du pilote décide seule du nombre d'essais ;
- `--k-versions K` : la recherche au moment de répondre — K trajectoires TIRÉES (softmax des scores à `--temperature`, une graine par
  tirage) chacune dans sa propre version du code (`reflexion.environnement.essais`, P4 §5) ; takalaya lance les tests sur chacune, la
  première qui passe est gardée, les autres jetées ; le juge relance les vérifications sur la version gardée.
Ce qui est compté en plus de `code_boucle.resumer` : les essais par tâche (`solveur_bruite.essais_d_une_trajectoire` sur les actions), la part
des tâches à ≥ 2 essais, la part des réparations réussies au 1ᵉʳ / 2ᵉ / 3ᵉ essai, les écritures dont la valeur choisie est une note ou une
locale (`notes pointées`), les secondes par tâche et par pas. Sorties : `data/mesures/pilote.<modèle>.essais[-maxK|-kK].<splits>.{json,trajectoires.pkl}`.
"""

from __future__ import annotations

import argparse
import json
import pickle
import time
import zlib
from collections import Counter
from pathlib import Path

from pilote import code_boucle as CB
from pilote import code_demonstrations as CD
from pilote.code_essais import envelopper

MESURES = CB.MESURES
_ETAT = CB._ETAT


def notes_pointees_du_pilote(env) -> dict:
    """Les choix de valeur du pilote relevés pendant la tâche (`PiloteEssais` les range dans `caches_du_pilote(env)["choix_valeur"]`)."""
    from pilote.code_etat import caches_du_pilote
    choix = caches_du_pilote(env).get("choix_valeur", [])
    return {"décisions valeur d'une écriture": len(choix), "dont une note ou une locale": sum(1 for s in choix if s and s.split(":")[0] in ("note", "locale")),
            "par symbole": dict(Counter(s for s in choix if s and s.split(":")[0] in ("note", "locale")))}


def jouer(tache: dict) -> bytes:
    """`code_boucle.jouer`, plus les mesures des essais ; avec `k_versions`, K trajectoires tirées dans K versions (`essais`)."""
    import torch
    from reflexion.environnement import Environnement, essais
    from pilote.code_essais import solveur_bruite
    essais_d_une_trajectoire = solveur_bruite().essais_d_une_trajectoire
    torch.set_num_threads(1)
    pilote = _ETAT["pilote"]
    try:
        monde, tache, tests = CD.monde_de_la_tache(tache)
    except Exception as e:  # noqa: BLE001
        return zlib.compress(pickle.dumps({"id": tache["id"], "famille": tache["famille"], "split": tache["split"], "N": tache.get("N"),
                                           "erreur": tache.get("erreur"), "exclue": f"{type(e).__name__}: {str(e)[:200]}"}))
    env = Environnement(monde, tache, lanceur_de_tests=tests)
    debut = time.perf_counter()
    try:
        k_versions = _ETAT.get("k_versions")
        if not k_versions:
            bilan = CB.episode(env, pilote, pas_max=_ETAT.get("pas_max"), temps_max=_ETAT.get("temps_max", CB.TEMPS_MAX))
            bilan["notes pointées"] = notes_pointees_du_pilote(env)
        else:
            from reflexion import controles
            from pilote.code_renforcer import graine, tireur
            trajectoires, pointees = [], []

            def joueur_de(i: int):
                def jouer_dans(essai: Environnement) -> None:
                    choisir = tireur(graine(tache["id"], "tirage", i), _ETAT.get("température", 1.0)) if _ETAT.get("température") else None
                    b = CB.episode(essai, pilote, pas_max=_ETAT.get("pas_max"), temps_max=_ETAT.get("temps_max", CB.TEMPS_MAX), choisir=choisir)
                    for p in b["trajectoire"]:
                        p.pop("choix", None)
                    trajectoires.append(b)
                    pointees.append(notes_pointees_du_pilote(essai))
                return jouer_dans
            r = essais(env, [joueur_de(i) for i in range(k_versions)])
            if r["retenu"] is not None:
                env.agir("lancer_tests")
                env.agir("rendre fait")
            else:
                env.agir("rendre échec")
            juge = controles.verifier(env, env.pile[0], racine=True)
            b0 = trajectoires[r["retenu"]] if r["retenu"] is not None else trajectoires[-1]
            bilan = {**b0, "réussie": bool(juge) and all(v["ok"] for v in juge), "juge": [(v["sorte"], v["ok"], v["détail"][:200]) for v in juge],
                     "verdict rendu": env.verdict, "pas": sum(b["pas"] for b in trajectoires), "secondes": round(time.perf_counter() - debut, 2),
                     "versions": {"retenu": r["retenu"], "jouées": len(trajectoires), "verdicts": [e["verdict"] for e in r["essais"]]},
                     "notes pointées": pointees[r["retenu"]] if r["retenu"] is not None else pointees[-1]}
        bilan["issue"] = CD.issue(env, tache)
        bilan["réussie"] = bilan["réussie"] and CB.critere(tache["famille"], bilan["issue"])
        actions = [p["action"] for p in bilan["trajectoire"]]
        bilan["essais"] = essais_d_une_trajectoire(actions)
        from pilote.code_etat import caches_du_pilote
        bilan["candidats retirés"] = dict(caches_du_pilote(env).get("candidats retirés", {}))
        suivi = getattr(env, "_suivi_essais", None)
        if suivi is not None:
            bilan["suivi"] = {"essais ratés": len(suivi.rates), "faits écrits": suivi.ecrits, "faits refusés": suivi.non_ecrits,
                              "actions refusées (noeud inexistant)": suivi.refusees}
    finally:
        env.fermer()
    bilan.update({"id": tache["id"], "famille": tache["famille"], "split": tache["split"], "N": tache.get("N"), "erreur": tache.get("erreur")})
    return zlib.compress(pickle.dumps(bilan))


def resumer_essais(bilans: list[dict]) -> dict:
    """Les mesures propres aux essais, par côté puis sur tout : essais par tâche, réussite selon le nombre d'essais, notes pointées, coût."""
    sortie = {}
    for split in sorted({b["split"] for b in bilans}) + ["tout"]:
        bs = [b for b in bilans if split == "tout" or b["split"] == split]
        rep = [b for b in bs if b["famille"] == "réparation"]
        par_essais = Counter()
        for b in rep:
            par_essais[(min(b.get("essais", 0), 4), b["réussie"])] += 1
        pointees = sum(b.get("notes pointées", {}).get("dont une note ou une locale", 0) for b in bs)
        decisions = sum(b.get("notes pointées", {}).get("décisions valeur d'une écriture", 0) for b in bs)
        symboles = Counter()
        for b in bs:
            symboles.update(b.get("notes pointées", {}).get("par symbole", {}))
        retires, suivis = Counter(), Counter()
        for b in bs:
            retires.update(b.get("candidats retirés") or {})
            suivis.update(b.get("suivi") or {})
        secondes = [b["secondes"] for b in bs]
        pas = [b["pas"] for b in bs]
        sortie[split] = {
            "tâches": len(bs), "réussies": sum(b["réussie"] for b in bs),
            "réparation": {"tâches": len(rep), "réussies": sum(b["réussie"] for b in rep),
                           "à ≥ 2 essais": sum(1 for b in rep if b.get("essais", 0) >= 2),
                           "par essais (essais, réussie) : tâches": {f"{e} essai{'s' if e > 1 else ''}, {'réussie' if ok else 'ratée'}": n
                                                                      for (e, ok), n in sorted(par_essais.items())},
                           "versions": dict(Counter(json.dumps(b.get("versions", {}).get("verdicts")) for b in rep if b.get("versions")))},
            "candidats retirés par les masques (par sorte)": dict(retires), "suivi des essais": dict(suivis),
            "rendues fait à tort (réparation)": sum(1 for b in rep if b.get("verdict rendu") == "fait" and not b["réussie"]),
            "notes pointées": {"décisions valeur d'une écriture": decisions, "dont une note ou une locale": pointees, "par symbole": dict(symboles)},
            "secondes par tâche": CB.quantiles(secondes), "pas par tâche": CB.quantiles(pas),
            "ms par pas (médiane des tâches)": CB.quantiles([1000 * b["secondes"] / max(1, b["pas"]) for b in bs]),
        }
    return sortie


def main() -> None:
    parser = argparse.ArgumentParser(description="la boucle fermée du pilote à essais (P5)")
    parser.add_argument("--modele", type=Path, required=True)
    parser.add_argument("--splits", default="dev,test")
    parser.add_argument("--processus", type=int, default=6)
    parser.add_argument("--limite", type=int, default=None)
    parser.add_argument("--sortie", type=Path, default=None)
    parser.add_argument("--delai", type=float, default=900.0)
    parser.add_argument("--temps-max", type=float, default=CB.TEMPS_MAX)
    parser.add_argument("--pas-max", type=int, default=None)
    parser.add_argument("--familles", default=None)
    parser.add_argument("--ids", default=None, help="les ids des tâches à jouer, séparés par des virgules, ou un fichier (un id par ligne)")
    parser.add_argument("--essais-max", type=int, default=None, help="essais ratés au plus avant que seules rembobiner / rendre restent")
    parser.add_argument("--k-versions", type=int, default=0, help="K trajectoires tirées dans K versions (`essais`), la première verte gardée")
    parser.add_argument("--temperature", type=float, default=1.0)
    parser.add_argument("--sans-traits", default="", help="traits du modèle retirés à la boucle (ex. rendre_sur_vert,masque_essais_rates)")
    parser.add_argument("--traits-en-plus", default="", help="traits de règle ajoutés à la boucle (masque_essais_rates, rendre_sur_vert : des "
                        "masques du constructeur, sans ligne neuve dans l'état ; pour un modèle entraîné sans eux)")
    parser.add_argument("--inference", choices=("numpy", "torch", "complet"), default="numpy")
    arguments = parser.parse_args()
    debut = time.perf_counter()
    from pilote.code_etat import Vocabulaire
    taches = CD.preparer("v3")
    _ETAT.update(CD._ETAT)
    splits = set(arguments.splits.split(","))
    taches = [t for t in taches if t["split"] in splits and t.get("erreur") is None and t["famille"] != "commit"]
    if arguments.familles:
        taches = [t for t in taches if t["famille"] in set(arguments.familles.split(","))]
    if arguments.ids:
        voulus = set(Path(arguments.ids).read_text(encoding="utf-8").split("\n") if Path(arguments.ids).is_file() else arguments.ids.split(","))
        taches = [t for t in taches if t["id"] in voulus]
    if arguments.limite:
        taches = taches[:: max(1, len(taches) // arguments.limite)][:arguments.limite]
    _ETAT.update(pas_max=arguments.pas_max, temps_max=arguments.temps_max, k_versions=arguments.k_versions,
                 température=arguments.temperature if arguments.k_versions else None)
    reseau = CB.charger_reseau(arguments.modele)
    dossier = CB.dossier_du_vocabulaire(reseau, "v3")
    vocabulaire = Vocabulaire.lire(dossier / "vocabulaire.json")
    alphabet, tok = CB.alphabet_du_dossier(dossier)
    pilote = CB.Pilote(reseau, vocabulaire, _ETAT["jetons"], rapide=arguments.inference, alphabet=alphabet, tok=tok)
    if arguments.sans_traits:
        pilote.traits = frozenset(t for t in pilote.traits if t not in set(arguments.sans_traits.split(",")))
    if arguments.traits_en_plus:
        pilote.traits = frozenset(pilote.traits) | set(arguments.traits_en_plus.split(","))
    _ETAT["pilote"] = envelopper(pilote, arguments.essais_max)
    print(f"{len(taches)} tâches ; préparation {time.perf_counter() - debut:.0f} s ; vocabulaire {dossier} ({len(vocabulaire.symboles)}) ; "
          f"traits {sorted(reseau.traits)}", flush=True)
    bilans, exclues = [], []
    for k, (tache, brut) in enumerate(CB.executer_avec_delai(taches, arguments.processus, arguments.delai, fonction=jouer)):
        if brut is None:
            bilans.append({"id": tache["id"], "famille": tache["famille"], "split": tache["split"], "N": tache.get("N"), "erreur": tache.get("erreur"),
                           "réussie": False, "juge": [], "verdict rendu": None, "pas": 0, "profondeur max": 0, "hors du masque": 0, "refusées": 0,
                           "lancer_tests en échec": 0, "impasse": "temps", "exception": "tuée au délai", "secondes": arguments.delai,
                           "trajectoire": [], "coûts": [], "essais": 0})
            continue
        b = pickle.loads(zlib.decompress(brut))
        if b.get("exclue"):
            exclues.append((b["id"], b["exclue"]))
            continue
        bilans.append(b)
        if (k + 1) % 50 == 0:
            print(f"  {k + 1}/{len(taches)} · {time.perf_counter() - debut:.0f} s · réussies {sum(b['réussie'] for b in bilans)}", flush=True)
    resume = {"modèle": str(arguments.modele), "paramètres": sum(p.numel() for p in reseau.parameters()), "essais max": arguments.essais_max,
              "k versions": arguments.k_versions, "température": arguments.temperature, "traits": sorted(pilote.traits), "secondes": round(time.perf_counter() - debut),
              "exclues": exclues, "essais": resumer_essais(bilans), **CB.resumer(bilans)}
    suffixe = (f"-max{arguments.essais_max}" if arguments.essais_max else "") + (f"-sans-{arguments.sans_traits.replace(',', '-')}" if arguments.sans_traits else "") + (f"-plus-{arguments.traits_en_plus.replace(',', '-')}" if arguments.traits_en_plus else "") + (f"-k{arguments.k_versions}-t{arguments.temperature:g}" if arguments.k_versions else "")
    nom = arguments.sortie or MESURES / f"pilote.{arguments.modele.stem.removeprefix('pilote-')}.essais{suffixe}.{arguments.splits.replace(',', '-')}"
    MESURES.mkdir(parents=True, exist_ok=True)
    Path(f"{nom}.json").write_text(json.dumps(resume, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    with open(f"{nom}.trajectoires.pkl", "wb") as f:
        pickle.dump(bilans, f)
    print(json.dumps({k: v for k, v in resume.items() if k != "dev" and k != "test"}, ensure_ascii=False, indent=1, default=str)[:6000])
    for split in ("dev", "test"):
        if split in resume:
            print(split, json.dumps({k: resume[split][k] for k in ("tâches", "réussies", "familles")}, ensure_ascii=False, default=str)[:3000])


if __name__ == "__main__":
    main()
