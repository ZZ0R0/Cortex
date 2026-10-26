#!/usr/bin/env python3
"""L'audit du bruit du corrigé V2 (PLAN-INTELLECT §8.11, étape 4) : tire des faits alignés et des négatifs, et mesure les jugements lus.

    .venv/bin/python poc/mesures/audit_wikidata.py tirer --vague 1        # 300 faits (30 relations les plus fréquentes + rares) + 100 négatifs
    .venv/bin/python poc/mesures/audit_wikidata.py mesurer --vague 1      # le bruit par relation, avant et après le filtre

À quoi ça sert : un fait aligné à distance n'est pas toujours dit par sa phrase. Exemple : l'article d'une personne née à Varsovie,
« In 1995 she moved back to Warsaw » → (S, place of birth, Warsaw) est aligné, mais la phrase ne dit pas la naissance : c'est du bruit.
Un humain (ici l'assistant) lit chaque phrase tirée et juge « la phrase dit-elle la relation ? » : oui / non / douteux. Le bruit d'une
relation = non / (oui + non + douteux) ; au-dessus de 20 %, la relation reçoit un filtre (`wikidata_aligner.FILTRES_PAR_RELATION`).
Pour un négatif (deux entités sans fait Wikidata), la question est : « la phrase dit-elle quand même une relation entre elles ? »
(une relation de Wikidata, quelle qu'elle soit) ; oui = négatif faux (Wikidata incomplet).

Ce qu'il fait :
- `tirer` : lit les faits alignés du partage train sur `--parts` parts tirées au hasard (graine fixe), garde un réservoir par relation,
  tire 8 faits par relation pour les 30 relations les plus fréquentes (240) et 60 faits parmi les relations de rang 31 à 300 (une par
  relation, au hasard), plus 100 négatifs ; écrit `poc/data/jeux/wikidata-aligne/audit/vagueN.fiches.jsonl` (id, relation, phrase où
  l'objet est entre [[ ]], le sujet entre {{ }} s'il y est écrit) et `vagueN.a_juger.tsv` (id, relation, phrase marquée) à lire ;
- `mesurer` : lit `poc/mesures/audit_wikidata.vagueN.jugements.tsv` (id, oui|non|douteux, justification) et les fiches ; rend le bruit
  par relation, global, et sur les seuls faits que le filtre garde (`garde_par_filtre` ou un filtre plus récent, recalculé) ; pour les
  négatifs, la part de négatifs faux.
"""

from __future__ import annotations

import argparse
import gzip
import json
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
if str(RACINE_POC) not in sys.path:
    sys.path.insert(0, str(RACINE_POC))

from jeux.wikidata_aligner import SORTIE, garder, garder_negatif  # noqa: E402

DOSSIER_AUDIT = SORTIE / "audit"
JUGEMENTS = RACINE_POC / "mesures"
RESERVOIR = 200


def marquer(phrase: str, debut: int, fin: int, sujet: tuple[int, int] | None = None) -> str:
    """La phrase avec l'objet entre [[ ]] (et le sujet entre {{ }} si on sait où il est). Exemple : (« born in Warsaw », 8, 14) →
    « born in [[Warsaw]] »."""
    marques = [(debut, "[["), (fin, "]]")]
    if sujet:
        marques += [(sujet[0], "{{"), (sujet[1], "}}")]
    sortie = phrase
    for position, marque in sorted(marques, reverse=True):
        sortie = sortie[:position] + marque + sortie[position:]
    return sortie


def lire_faits(chemins: list[Path]):
    """Les faits alignés de plusieurs fichiers `faits-partNNNN.jsonl.gz`, un dictionnaire par fait."""
    for chemin in chemins:
        with gzip.open(chemin, "rt", encoding="utf-8") as f:
            for ligne in f:
                yield json.loads(ligne)


def tirer(vague: int, parts: int = 24, graine: int = 7, partage: str = "train", condition=None, par_relation: int = 8, rares: int = 60,
          nombre_negatifs: int = 100, condition_negatif=None) -> dict:
    """Le tirage de l'audit (voir l'en-tête). `condition(fait)` : ne tirer que les faits qui la vérifient (la réaudit filtrée) ;
    `condition_negatif` de même pour les négatifs ; `par_relation` faits par relation fréquente, `rares` relations rares."""
    hasard = random.Random(graine + vague)
    fichiers = sorted((SORTIE / partage).glob("faits-part*.jsonl.gz"))
    choisis = hasard.sample(fichiers, min(parts, len(fichiers)))
    reservoirs: dict[str, list] = defaultdict(list)
    vus: Counter = Counter()
    for fait in lire_faits(choisis):
        if condition is not None and not condition(fait):
            continue
        cle = f"{fait['pid']} {fait['relation']}"
        vus[cle] += 1
        r = reservoirs[cle]
        if len(r) < RESERVOIR:
            r.append(fait)
        else:
            k = hasard.randrange(vus[cle])
            if k < RESERVOIR:
                r[k] = fait
    classement = [cle for cle, _ in vus.most_common()]
    fiches = []
    for cle in classement[:30]:
        for fait in hasard.sample(reservoirs[cle], min(par_relation, len(reservoirs[cle]))):
            fiches.append(("frequente", cle, fait))
    relations_rares = classement[30:300]
    for cle in hasard.sample(relations_rares, min(rares, len(relations_rares))):
        fiches.append(("rare", cle, hasard.choice(reservoirs[cle])))
    negatifs = []
    for chemin in choisis[:4]:
        with gzip.open(str(chemin).replace("/faits-", "/negatifs-"), "rt", encoding="utf-8") as f:
            for ligne in f:
                n = json.loads(ligne)
                if condition_negatif is None or condition_negatif(n):
                    negatifs.append(n)
    negatifs = hasard.sample(negatifs, min(nombre_negatifs, len(negatifs)))
    DOSSIER_AUDIT.mkdir(parents=True, exist_ok=True)
    with open(DOSSIER_AUDIT / f"vague{vague}.fiches.jsonl", "w", encoding="utf-8") as f, \
            open(DOSSIER_AUDIT / f"vague{vague}.a_juger.tsv", "w", encoding="utf-8") as g:
        for n, (strate, cle, fait) in enumerate(fiches):
            ident = f"v{vague}fait-{n:03d}"
            sujet = (fait["sujet_tiers"]["debut"], fait["sujet_tiers"]["fin"]) if fait["sorte"] == "tiers" else None
            phrase = marquer(fait["phrase"], fait["position"]["debut"], fait["position"]["fin"], sujet)
            f.write(json.dumps({"id": ident, "strate": strate, "fait": fait, "phrase_marquee": phrase}, ensure_ascii=False) + "\n")
            sujet_nom = fait["sujet_tiers"]["nom"] if fait["sorte"] == "tiers" else fait["titre"]
            g.write(f"{ident}\t{fait['relation']}\t{sujet_nom}\t{fait['objet'].get('libelle') or fait['objet'].get('valeur')}\t{phrase}\n")
        for n, neg in enumerate(negatifs):
            ident = f"v{vague}neg-{n:03d}"
            phrase = neg["phrase"]
            b = neg["b"]
            a = neg["a"]
            phrase_m = marquer(phrase, b["debut"], b["fin"], (a["debut"], a["fin"]) if "debut" in a else None)
            f.write(json.dumps({"id": ident, "strate": "negatif", "negatif": neg, "phrase_marquee": phrase_m}, ensure_ascii=False) + "\n")
            g.write(f"{ident}\taucune\t{a['nom']}\t{b['nom']}\t{phrase_m}\n")
    return {"fichiers_lus": len(choisis), "faits_vus": sum(vus.values()), "fiches": len(fiches), "negatifs": len(negatifs),
            "relations": len(vus)}


def lire_jugements(chemin: Path) -> dict[str, tuple[str, str]]:
    """`audit_wikidata.vagueN.jugements.tsv` → {id : (jugement, justification)} ; les lignes « # » sont des commentaires."""
    sortie = {}
    for ligne in chemin.read_text(encoding="utf-8").splitlines():
        if not ligne.strip() or ligne.startswith("#"):
            continue
        ident, jugement, *reste = ligne.split("\t")
        sortie[ident] = (jugement.strip(), reste[0] if reste else "")
    return sortie


def mesurer(vague: int, filtre=garder) -> dict:
    """Le bruit par relation et global, avant et après le filtre ; la part de négatifs faux (voir l'en-tête)."""
    fiches = [json.loads(l) for l in open(DOSSIER_AUDIT / f"vague{vague}.fiches.jsonl", encoding="utf-8")]
    jugements = lire_jugements(JUGEMENTS / f"audit_wikidata.vague{vague}.jugements.tsv")
    par_relation: dict[str, Counter] = defaultdict(Counter)
    total, filtre_total, strates = Counter(), Counter(), defaultdict(Counter)
    negatifs = Counter()
    for x in fiches:
        if x["id"] not in jugements:
            continue
        j = jugements[x["id"]][0]
        if x["strate"] == "negatif":
            negatifs[j] += 1
            continue
        fait = x["fait"]
        cle = f"{fait['pid']} {fait['relation']}"
        par_relation[cle][j] += 1
        total[j] += 1
        strates[x["strate"]][j] += 1
        if filtre(fait):
            par_relation[cle]["filtre:" + j] += 1
            filtre_total[j] += 1

    def bruit(c: Counter, prefixe: str = "") -> float | None:
        n = sum(c[prefixe + k] for k in ("oui", "non", "douteux"))
        return round(c[prefixe + "non"] / n, 3) if n else None

    relations = {cle: {"oui": c["oui"], "non": c["non"], "douteux": c["douteux"], "bruit": bruit(c),
                       "gardes": sum(c["filtre:" + k] for k in ("oui", "non", "douteux")), "bruit_apres_filtre": bruit(c, "filtre:")}
                 for cle, c in sorted(par_relation.items(), key=lambda x: -sum(x[1][k] for k in ("oui", "non", "douteux")))}
    return {"vague": vague, "juges": sum(total.values()), "global": dict(total), "bruit_global": bruit(total),
            "apres_filtre": dict(filtre_total), "bruit_apres_filtre": bruit(filtre_total),
            "strates": {k: {"compte": dict(v), "bruit": bruit(v)} for k, v in strates.items()},
            "negatifs": dict(negatifs), "negatifs_faux": round(negatifs["oui"] / max(1, sum(negatifs.values())), 3),
            "par_relation": relations}


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("etape", choices=["tirer", "mesurer"])
    p.add_argument("--vague", type=int, default=1)
    p.add_argument("--parts", type=int, default=24)
    p.add_argument("--filtres", action="store_true", help="tirer seulement des faits gardés par le filtre (réaudit)")
    a = p.parse_args(argv)
    if a.etape == "tirer":
        if a.filtres:   # la réaudit : 4 faits par relation fréquente, 30 relations rares, 50 négatifs, tous gardés par les filtres
            r = tirer(a.vague, a.parts, condition=garder, par_relation=4, rares=30, nombre_negatifs=50, condition_negatif=garder_negatif)
        else:
            r = tirer(a.vague, a.parts)
        print(json.dumps(r, ensure_ascii=False))
    else:
        r = mesurer(a.vague)
        (DOSSIER_AUDIT / f"vague{a.vague}.mesure.json").write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
        print(json.dumps({k: v for k, v in r.items() if k != "par_relation"}, ensure_ascii=False, indent=1))
        for cle, x in r["par_relation"].items():
            print(f"{cle[:45]:<45} oui {x['oui']:>2} non {x['non']:>2} douteux {x['douteux']:>2} bruit {x['bruit']} "
                  f"→ gardés {x['gardes']}, bruit {x['bruit_apres_filtre']}")


if __name__ == "__main__":
    main()
