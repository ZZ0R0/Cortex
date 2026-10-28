#!/usr/bin/env python3
"""Wikipédia anglais par étapes : une base takalaya par tranche de 24 parts d'analyse, les tranches l'une après l'autre.

    .venv/bin/python poc/ingestion/wikipedia_par_etapes.py                 # toutes les bases qui manquent, dans l'ordre
    .venv/bin/python poc/ingestion/wikipedia_par_etapes.py --bases 0       # la première seulement (pour mesurer)
    .venv/bin/python poc/ingestion/wikipedia_par_etapes.py --bases 3-5     # les bases 3, 4 et 5

À quoi ça sert : la base de Wikipédia anglais entière ne tient pas en mémoire pendant l'ingestion (mesuré : ~1 Go de mémoire du
processus principal par part d'analyse, 512 parts, 62 Go sur la machine). On construit donc 22 bases de 24 parts chacune
(`poc/data/takalaya/wikipedia/wikipedia-00.rkyv` … `wikipedia-21.rkyv`, la dernière avec les 8 parts restantes), que `takalaya.Archives`
lit ensuite comme une seule (D60), sans les charger.

Exemple : la base 02 couvre les parts 48 à 71 ; ses titres sont les lignes d_48 … d_72 − 1 du fichier de titres, d_48 étant le nombre de
documents des 48 premières parts (`vers_takalaya.comptes_par_part`, cache `comptes.json` dans le dossier des parts).

Ce qu'il fait : pour chaque base, dans l'ordre, (1) saute celle dont le `.rapport.json` existe déjà (reprise après interruption : le rapport
est écrit après la sauvegarde, donc une base avec rapport est complète) ; (2) s'arrête proprement si la mémoire disponible (`MemAvailable`)
ou le disque libre passent sous les seuils ; (3) lance `vers_takalaya.py --source wikipedia --parts-debut K --parts-max 24 --sortie …` dans
un SOUS-PROCESSUS — la mémoire du principal (la base) est rendue au système entre deux bases, ce qu'une boucle dans un même processus ne
garantit pas ; (4) écrit une ligne par base dans `journal.jsonl` (durée, mémoire du principal au pic, taille, événements, liens).
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

RACINE_POC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE_POC))

from cortex import parallele  # noqa: E402

PARTS_PAR_BASE = 24
DOSSIER_BASES = RACINE_POC / "data" / "takalaya" / "wikipedia"
DOSSIER_PARTS = RACINE_POC / "data" / "analyse" / "wikipedia"
SCRIPT_INGESTION = RACINE_POC / "ingestion" / "vers_takalaya.py"
# Le seuil de récurrence d'un groupe nominal, PAR BASE : 200 vaut pour le corpus entier (19,4 Go) ; une base de 24 parts en est un
# vingt-et-unième (910 Mo de texte), soit 3,5 fois Wikipédia simplifié (262 Mo, seuil 20). On garde 20 : le régime du simplifié.
SEUIL_GROUPE = 20
PROCESSUS_INGESTION = None   # selon la mémoire et les cœurs (`vers_takalaya.processus_pour_ingestion`) ; 12 avant les tâches par tranches
MEMOIRE_MIN_GO = 8.0
DISQUE_MIN_GO = 20.0


def nom_base(k: int) -> str:
    """Le nom de la k-ième base : `wikipedia-02`."""
    return f"wikipedia-{k:02d}"


def tranches(parts_total: int, parts_par_base: int = PARTS_PAR_BASE) -> list[tuple[int, int, int]]:
    """Les bases à construire : `(numéro, première part, nombre de parts)`.

    Exemple : `tranches(512, 24)` rend 22 tranches, `(0, 0, 24)`, `(1, 24, 24)`, …, `(21, 504, 8)`.
    """
    return [(k, k * parts_par_base, min(parts_par_base, parts_total - k * parts_par_base))
            for k in range((parts_total + parts_par_base - 1) // parts_par_base)]


def disque_libre_go(dossier: Path) -> float:
    """Les gigaoctets libres sur le disque qui porte `dossier` (ou son premier parent existant)."""
    d = dossier
    while not d.exists():
        d = d.parent
    return shutil.disk_usage(d).free / 1e9


def numeros_demandes(texte: str | None, total: int) -> list[int]:
    """`--bases` : `0`, `3-5`, `0,4,7` ; absent → toutes."""
    if not texte:
        return list(range(total))
    numeros: list[int] = []
    for morceau in texte.split(","):
        if "-" in morceau:
            a, b = morceau.split("-", 1)
            numeros.extend(range(int(a), int(b) + 1))
        else:
            numeros.append(int(morceau))
    return [n for n in numeros if 0 <= n < total]


def construire_base(k: int, debut: int, n: int, dossier_bases: Path, processus: int, seuil: int) -> dict:
    """Construit la base k (parts `debut` … `debut + n − 1`) dans un sous-processus et rend son rapport, enrichi de la durée mesurée ici.

    Exemple : `construire_base(2, 48, 24, …)` écrit `wikipedia-02.rkyv`, `.rapport.json`, `.txt`, et le journal du sous-processus dans
    `wikipedia-02.log`. Un sous-processus qui échoue (code de retour non nul, ou pas de rapport) lève `RuntimeError`.
    """
    sortie = dossier_bases / f"{nom_base(k)}.rkyv"
    journal = dossier_bases / f"{nom_base(k)}.log"
    commande = [sys.executable, str(SCRIPT_INGESTION), "--source", "wikipedia", "--parts-debut", str(debut), "--parts-max", str(n),
                "--seuil-groupe", str(seuil), *(["--processus-ingestion", str(processus)] if processus else []), "--sortie", str(sortie)]
    t0 = time.time()
    with open(journal, "w", encoding="utf-8") as f:
        code = subprocess.run(commande, stdout=f, stderr=subprocess.STDOUT, cwd=str(RACINE_POC.parent)).returncode
    rapport_fichier = sortie.with_suffix(".rapport.json")
    if code != 0 or not rapport_fichier.exists():
        raise RuntimeError(f"la base {nom_base(k)} a échoué (code {code}) : voir {journal}")
    rapport = json.loads(rapport_fichier.read_text(encoding="utf-8"))
    rapport["duree_mesuree_s"] = round(time.time() - t0)
    return rapport


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--bases", default=None, help="les numéros de base à construire (`0`, `3-5`, `0,4,7`) ; défaut : toutes celles qui manquent")
    p.add_argument("--parts-par-base", type=int, default=PARTS_PAR_BASE)
    p.add_argument("--processus-ingestion", type=int, default=PROCESSUS_INGESTION, help="défaut : selon la mémoire et les cœurs")
    p.add_argument("--seuil-groupe", type=int, default=SEUIL_GROUPE)
    p.add_argument("--dossier", type=Path, default=DOSSIER_BASES, help="où écrire les bases (défaut : data/takalaya/wikipedia/)")
    p.add_argument("--memoire-min-go", type=float, default=MEMOIRE_MIN_GO, help="ne pas lancer une base sous ce seuil de mémoire disponible")
    p.add_argument("--disque-min-go", type=float, default=DISQUE_MIN_GO, help="ne pas lancer une base sous ce seuil de disque libre")
    p.add_argument("--sans-lecteur", action="store_true",
                   help="ingérer sans la règle du lecteur appris (CORTEX_SANS_LECTEUR=1 pour les sous-processus) : pas de modèle torch "
                        "dans les ouvriers, donc pas de carte graphique partagée avec un entraînement ; la base 00 a été construite ainsi")
    args = p.parse_args(argv)
    if args.sans_lecteur:
        os.environ["CORTEX_SANS_LECTEUR"] = "1"      # hérité par les sous-processus

    parts = parallele.parts_analysees(DOSSIER_PARTS)
    if len(parts) < parallele.PARTS_ANALYSE:
        print(f"analyse incomplète : {len(parts)} parts sur {parallele.PARTS_ANALYSE} dans {DOSSIER_PARTS}", file=sys.stderr)
        return 1
    toutes = tranches(len(parts), args.parts_par_base)
    a_faire = [toutes[k] for k in numeros_demandes(args.bases, len(toutes))]
    args.dossier.mkdir(parents=True, exist_ok=True)
    journal = args.dossier / "journal.jsonl"
    print(f"╭─ Wikipédia anglais par étapes : {len(toutes)} bases de {args.parts_par_base} parts, {len(a_faire)} demandées → {args.dossier}")
    debut_total = time.time()
    faites = 0
    for k, debut, n in a_faire:
        if (args.dossier / f"{nom_base(k)}.rapport.json").exists():
            print(f"│  {nom_base(k)}  déjà là (rapport présent), sautée")
            continue
        memoire, disque = parallele.memoire_libre_go(), disque_libre_go(args.dossier)
        if memoire < args.memoire_min_go or disque < args.disque_min_go:
            print(f"╰─ arrêt avant {nom_base(k)} : {memoire:.0f} Go de mémoire disponible (seuil {args.memoire_min_go:.0f}), "
                  f"{disque:.0f} Go de disque libre (seuil {args.disque_min_go:.0f}) ; relancer la même commande pour reprendre")
            return 2
        print(f"│  {nom_base(k)}  parts {debut}–{debut + n - 1} ({n}) ; mémoire disponible {memoire:.0f} Go, disque libre {disque:.0f} Go", flush=True)
        try:
            rapport = construire_base(k, debut, n, args.dossier, args.processus_ingestion, args.seuil_groupe)
        except RuntimeError as erreur:
            print(f"╰─ {erreur}", file=sys.stderr)
            return 3
        ligne = {"base": nom_base(k), "parts_debut": debut, "parts": n, "documents": rapport.get("documents"),
                 "duree_s": rapport["duree_mesuree_s"], "duree_groupes_s": rapport.get("duree_groupes_s"),
                 "duree_ingestion_s": rapport.get("duree_ingestion_s"), "memoire_principal_pic_mo": rapport.get("memoire_principal_pic_mo"),
                 "memoire_ouvrier_mo": rapport.get("memoire_ouvrier_mo"), "taille_octets": rapport.get("taille_octets"),
                 "evenements": rapport.get("evenements"), "liens": rapport.get("liens"), "notion_count": rapport.get("notion_count"),
                 "groupes_retenus": rapport.get("groupes_retenus"), "seuil_groupe": args.seuil_groupe,
                 # ce qui change le contenu d'une base et doit être le même pour les 22 : la règle du lecteur appris et son appareil
                 "sans_lecteur": bool(os.environ.get("CORTEX_SANS_LECTEUR")), "lecteur_appareil": os.environ.get("CORTEX_LECTEUR_APPAREIL"),
                 "fin": time.strftime("%Y-%m-%d %H:%M:%S")}
        with open(journal, "a", encoding="utf-8") as f:
            f.write(json.dumps(ligne, ensure_ascii=False) + "\n")
        faites += 1
        print(f"│  {nom_base(k)}  {rapport.get('documents', 0):,} documents, {rapport.get('evenements', 0):,} événements, "
              f"{rapport.get('taille_octets', 0) / 1e9:.2f} Go, principal {rapport.get('memoire_principal_pic_mo', 0):,} Mo au pic, "
              f"en {rapport['duree_mesuree_s']} s", flush=True)
    print(f"╰─ {faites} base(s) construite(s) en {time.time() - debut_total:.0f} s · journal : {journal}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
